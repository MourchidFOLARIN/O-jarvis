import { useEffect, useState } from "react";

import type { EngineClient } from "../../lib/engine/client";
import { useEngineStore } from "../../lib/engine/store";
import type { ShownImage } from "../../lib/engine/types";

/** Adresse locale déjà lue : un remontage ne redemande pas l'image au moteur (elle est effacée). */
const loaded = new Map<string, Promise<string | null>>();

/** Oublie les copies locales (les tests). */
export function forgetShownImages(): void {
  loaded.clear();
}

/** Lit l'image une fois, la garde en mémoire pour l'enregistrer, et efface la copie du moteur. */
export function loadShownImage(client: EngineClient, id: string): Promise<string | null> {
  const known = loaded.get(id);
  if (known) return known;
  const pending = client.blob(`/v1/images/${encodeURIComponent(id)}`).then(async (blob) => {
    if (!blob) return null;
    const url = URL.createObjectURL(blob);
    await client.delete(`/v1/images/${encodeURIComponent(id)}`).catch(() => undefined);
    return url;
  });
  loaded.set(id, pending);
  return pending;
}

export function fileNameFor(image: ShownImage): string {
  const safe = image.kind.replace(/[^a-z0-9_-]/gi, "") || "image";
  const ext = image.mime === "image/png" ? "png" : "jpg";
  return safe === "ecran" ? `capture-ecran.${ext}` : `${safe}.${ext}`;
}

/** Enregistre la copie déjà affichée. Le moteur ne la détient plus. */
export function saveShownImage(url: string, name: string): void {
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export function labelFor(kind: string): string {
  return kind === "ecran" ? "Capture de ton écran" : "Image jointe";
}

/** `missing` : le moteur l'a déjà effacée (rechargement de la page, envoi terminé). */
export function useShownImage(id: string): { url: string | null; missing: boolean } {
  const client = useEngineStore((s) => s.client);
  const [url, setUrl] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    if (!client) return;
    let cancelled = false;
    void loadShownImage(client, id).then((next) => {
      if (cancelled) return;
      if (next) setUrl(next);
      else setMissing(true);
    });
    return () => {
      cancelled = true;
    };
  }, [client, id]);

  return { url, missing };
}
