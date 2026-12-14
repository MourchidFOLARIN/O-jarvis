"""Capture de l'écran : portail xdg-desktop-portal sous Wayland, X11 en direct.

- Wayland (GNOME 50 ici) : seule voie possible, le portail `org.freedesktop.portal.Screenshot`
  (D-Bus). Il enregistre une image et en rend l'adresse ; Jarvis la lit, puis l'efface.
- X11 : capture directe (`mss`). Sert aussi aux tests, sous Xvfb.

L'image est réduite (le texte reste lisible) et réencodée en JPEG. Elle ne quitte la machine
que dans deux cas : la lecture « en ligne », choisie explicitement, ou un envoi sur Telegram
validé au préalable. Une capture montrée dans l'app n'est gardée que le temps de l'affichage.
"""

from __future__ import annotations

import asyncio
import io
import os
import secrets
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import unquote, urlsplit

from ojarvis.core.errors import UnavailableError
from ojarvis.core.logs import get_logger

log = get_logger(__name__)

PORTAL_TIMEOUT_S = 30.0
#: Identifiant sous lequel le portail reconnaît l'application installée (fichier .desktop).
PORTAL_APP_ID = "io.github.octavebahoun.ojarvis"
#: Le message tient dans la colonne d'erreur d'une étape de plan (500 caractères).
_PORTAL_RESET = (
    "dbus-send --session --dest=org.freedesktop.impl.portal.PermissionStore "
    "/org/freedesktop/impl/portal/PermissionStore "
    "org.freedesktop.impl.portal.PermissionStore.DeletePermission "
    f"string:screenshot string:{PORTAL_APP_ID}"
)
_PORTAL_WHERE = (
    " Hors Flatpak, Paramètres → Applications ne liste pas O-jarvis. "
    f"Pour que GNOME redemande, devant le PC : {_PORTAL_RESET}"
)


def portal_refusal(*, timed_out: bool) -> str:
    """Où redonner l'accord : le portail, pas un réglage de GNOME qui n'existe pas.

    Une application installée hors Flatpak n'apparaît pas dans Paramètres → Applications.
    Le refus est retenu par le magasin de permissions du portail ; l'effacer fait réapparaître
    la demande, sur l'écran du PC.
    """
    if timed_out:
        lead = (
            "Capture refusée par le bureau (GNOME), pas par Jarvis : personne n'a répondu "
            "sur l'écran du PC. Depuis Telegram, accepte devant la machine."
        )
    else:
        lead = (
            "Capture refusée par le bureau (GNOME), pas par Jarvis. L'accord se donne sur "
            "l'écran du PC ; depuis Telegram, une fois devant la machine."
        )
    return lead + _PORTAL_WHERE


def session_type() -> str:
    """« wayland » ou « x11 » (la variable du système, sinon la présence d'un affichage)."""
    kind = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if kind in ("wayland", "x11"):
        return kind
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    return "x11" if os.environ.get("DISPLAY") else "aucun"


def shrink(png_or_any: bytes, *, max_side: int) -> bytes:
    """Image réduite (plus grand côté ≤ max_side) en JPEG : moins de jetons pour le modèle."""
    from PIL import Image  # noqa: PLC0415

    with Image.open(io.BytesIO(png_or_any)) as image:
        rgb = image.convert("RGB")
        rgb.thumbnail((max_side, max_side))
        out = io.BytesIO()
        rgb.save(out, "JPEG", quality=85)
        return out.getvalue()


def _fraction_box(
    zone: tuple[float, float, float, float], width: int, height: int
) -> tuple[int, int, int, int]:
    """Zone en fractions de l'image (origine en haut à gauche) ramenée à des pixels."""
    x, y, w, h = zone
    left = max(0, min(width - 1, round(x * width)))
    top = max(0, min(height - 1, round(y * height)))
    right = max(left + 1, min(width, round((x + w) * width)))
    bottom = max(top + 1, min(height, round((y + h) * height)))
    return left, top, right, bottom


def for_display(
    raw: bytes,
    *,
    masks: Sequence[tuple[float, float, float, float]] = (),
    crop: tuple[float, float, float, float] | None = None,
    max_side: int = 1600,
) -> bytes:
    """JPEG à montrer : zones noircies, puis recadrage, puis réduction.

    Les fractions portent sur la capture entière. Masquer puis recadrer : une zone
    hors du cadre disparaît avec lui. D'autres images (un graphique, une page) pourront
    passer par le même chemin plus tard.
    """
    from PIL import Image, ImageDraw  # noqa: PLC0415

    try:
        with Image.open(io.BytesIO(raw)) as image:
            rgb = image.convert("RGB")
            if masks:
                draw = ImageDraw.Draw(rgb)
                width, height = rgb.size
                for zone in masks:
                    left, top, right, bottom = _fraction_box(zone, width, height)
                    draw.rectangle((left, top, right - 1, bottom - 1), fill=(0, 0, 0))
            if crop is not None:
                width, height = rgb.size
                rgb = rgb.crop(_fraction_box(crop, width, height))
            rgb.thumbnail((max_side, max_side))
            out = io.BytesIO()
            rgb.save(out, "JPEG", quality=85)
            return out.getvalue()
    except (OSError, ValueError) as exc:
        raise UnavailableError("Capture illisible.") from exc


def _capture_x11() -> bytes:
    import mss  # noqa: PLC0415
    import mss.tools  # noqa: PLC0415

    with mss.MSS() as grabber:
        monitor = grabber.monitors[0]  # tous les écrans réunis
        shot = grabber.grab(monitor)
        png = mss.tools.to_png(shot.rgb, shot.size)
    if png is None:  # pragma: no cover - to_png rend des octets sans fichier de sortie
        raise UnavailableError("Capture X11 impossible.")
    return png


def _capture_portal() -> bytes:
    """Demande une capture au portail (sans boîte de dialogue), attend sa réponse."""
    from jeepney import DBusAddress, MatchRule, new_method_call  # noqa: PLC0415
    from jeepney.bus_messages import message_bus  # noqa: PLC0415
    from jeepney.io.blocking import open_dbus_connection  # noqa: PLC0415

    token = "ojarvis" + secrets.token_hex(6)
    with open_dbus_connection(bus="SESSION") as connection:
        sender = (connection.unique_name or "").lstrip(":").replace(".", "_")
        rule = MatchRule(
            type="signal",
            interface="org.freedesktop.portal.Request",
            member="Response",
            path=f"/org/freedesktop/portal/desktop/request/{sender}/{token}",
        )
        # La réponse arrive par un signal : on s'y abonne avant de poser la question.
        connection.send_and_get_reply(message_bus.AddMatch(rule))
        with connection.filter(rule) as responses:
            portal = DBusAddress(
                "/org/freedesktop/portal/desktop",
                bus_name="org.freedesktop.portal.Desktop",
                interface="org.freedesktop.portal.Screenshot",
            )
            options = {"handle_token": ("s", token), "interactive": ("b", False)}
            connection.send_and_get_reply(
                new_method_call(portal, "Screenshot", "sa{sv}", ("", options)), timeout=10
            )
            try:
                signal = connection.recv_until_filtered(responses, timeout=PORTAL_TIMEOUT_S)
            except TimeoutError as exc:
                # La demande est sur l'écran du PC : on le dit, on n'attend pas en silence.
                raise UnavailableError(portal_refusal(timed_out=True)) from exc
    code, results = signal.body
    if code != 0:
        raise UnavailableError(portal_refusal(timed_out=False))
    uri = results.get("uri", ("s", ""))[1]
    path = Path(unquote(urlsplit(uri).path))
    try:
        return path.read_bytes()
    finally:
        # Le portail a écrit la capture sur le disque : on ne la garde pas.
        path.unlink(missing_ok=True)


async def capture() -> bytes:
    """Capture brute de l'écran (PNG), selon la session."""
    kind = session_type()
    try:
        if kind == "wayland":
            return await asyncio.to_thread(_capture_portal)
        if kind == "x11":
            return await asyncio.to_thread(_capture_x11)
    except UnavailableError:
        raise
    except Exception as exc:
        log.warning("screen_capture_failed", session=kind, error=type(exc).__name__)
        raise UnavailableError(f"Capture d'écran impossible ({type(exc).__name__}).") from exc
    raise UnavailableError("Aucun écran à capturer (ni Wayland ni X11).")
