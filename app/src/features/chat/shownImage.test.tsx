import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { fakeEngine, renderScreen } from "../../test/render";
import { ChatMessage } from "./ChatMessage";
import { forgetShownImages } from "./shownImage";
import { type ChatItem, withLive } from "./useChat";

const WARNING =
  "Cette capture peut montrer des secrets (mot de passe, message, clé). Tu peux demander de masquer une zone ou de recadrer.";

function reply(over: Partial<ChatItem> = {}): ChatItem {
  return {
    key: "a1",
    id: 2,
    role: "assistant",
    content: "Voici ton écran.",
    status: "ok",
    meta: null,
    context: null,
    error: null,
    tools: [],
    plans: [],
    images: [{ id: "abc123", kind: "ecran", mime: "image/jpeg", warning: WARNING }],
    stronger: null,
    ...over,
  };
}

describe("Image jointe à la conversation", () => {
  beforeEach(() => {
    forgetShownImages();
  });

  it("affiche la capture, l'avertissement, et permet de l'enregistrer", async () => {
    const { client, calls } = fakeEngine((method) =>
      method === "DELETE" ? [204, null] : [200, {}],
    );
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined);
    renderScreen(
      <ul>
        <ChatMessage item={reply()} />
      </ul>,
      { client },
    );
    const image = await screen.findByRole("img", { name: "Capture de ton écran" });
    expect(image).toHaveAttribute("src", expect.stringMatching(/^blob:/));
    expect(screen.getByText(/peut montrer des secrets/)).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Enregistrer : Capture de ton écran" }),
    );
    expect(click).toHaveBeenCalled();
    await waitFor(() => {
      expect(
        calls.some((call) => call.method === "DELETE" && call.path === "/v1/images/abc123"),
      ).toBe(true);
    });
    click.mockRestore();
  });

  it("dit que la capture a été effacée quand le moteur ne l'a plus", async () => {
    const { client } = fakeEngine(() => [404, {}]);
    renderScreen(
      <ul>
        <ChatMessage
          item={reply({ images: [{ id: "partie", kind: "ecran", warning: WARNING }] })}
        />
      </ul>,
      { client },
    );
    expect(await screen.findByText("Cette capture a été effacée.")).toBeInTheDocument();
  });

  it("ne reste pas en chargement quand le moteur ne répond pas, et réessaie", async () => {
    let down = true;
    const { client } = fakeEngine((method) => {
      if (method === "DELETE") return [204, null];
      return down ? [503, {}] : [200, {}];
    });
    renderScreen(
      <ul>
        <ChatMessage item={reply()} />
      </ul>,
      { client },
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("lecture impossible");
    expect(screen.queryByText(/en chargement/)).not.toBeInTheDocument();
    down = false;
    await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("img", { name: "Capture de ton écran" })).toBeInTheDocument();
  });

  it("garde l'image quand la conversation rechargée ne la connaît plus", () => {
    const direct = reply();
    const stored = reply({ key: "m2", images: [] });
    const [item] = withLive([stored], [direct]);
    expect(item?.images).toEqual(direct.images);
  });
});
