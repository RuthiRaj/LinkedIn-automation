import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../lib/api";
import { makeCredential, makeOutreach } from "../../test/fixtures";
import { Outreach } from "./Outreach";

const mocks = vi.hoisted(() => ({
  api: {
    listOutreach: vi.fn(),
    createOutreach: vi.fn(),
    deleteOutreach: vi.fn(),
    getAICredential: vi.fn(),
  },
}));

vi.mock("../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/api")>();
  return { ...actual, api: mocks.api };
});

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/app/outreach"]}>
      <Outreach />
    </MemoryRouter>,
  );
}

describe("Outreach Drafter page", () => {
  beforeEach(() => {
    mocks.api.listOutreach.mockReset().mockResolvedValue({ total: 0, items: [] });
    mocks.api.getAICredential.mockReset().mockResolvedValue(makeCredential());
    mocks.api.createOutreach.mockReset();
    mocks.api.deleteOutreach.mockReset();
  });

  it("shows an empty state and the key setup hint before anything is generated", async () => {
    mocks.api.getAICredential.mockResolvedValue(null);

    renderPage();

    expect(await screen.findByText("No outreach drafts yet")).toBeInTheDocument();
    expect(screen.getByText(/Add your AI key in Settings/i)).toBeInTheDocument();
  });

  it("renders three distinct notes with copy buttons and no send button", async () => {
    mocks.api.listOutreach.mockResolvedValue({ total: 1, items: [makeOutreach()] });

    renderPage();

    expect(await screen.findByText("Shared context")).toBeInTheDocument();
    expect(screen.getByText("Specific compliment")).toBeInTheDocument();
    expect(screen.getByText("Direct ask")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Copy" })).toHaveLength(3);
    expect(screen.queryByRole("button", { name: /send/i })).not.toBeInTheDocument();
    expect(screen.getByText("Your drafts (1)")).toBeInTheDocument();
    expect(screen.getByText(/Follow-up sequence/i)).toBeInTheDocument();
  });

  it("enforces the 300-character display for each note", async () => {
    mocks.api.listOutreach.mockResolvedValue({ total: 1, items: [makeOutreach()] });

    renderPage();

    await screen.findByText("Shared context");
    const notes = makeOutreach().notes;
    for (const note of notes) {
      expect(note.text.length).toBeLessThanOrEqual(300);
    }
    expect(
      screen.getByText(`${notes[0]!.text.length} / 300 characters`),
    ).toBeInTheDocument();
  });

  it("generates notes from pasted text and shows the new draft immediately", async () => {
    mocks.api.createOutreach.mockResolvedValue(makeOutreach({ id: "outreach-2" }));
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("No outreach drafts yet");

    await user.type(screen.getByLabelText(/their name/i), "Amara Okafor");
    await user.type(
      screen.getByLabelText(/their about or profile text/i),
      "Amara leads design at Northwind Studio.",
    );
    await user.click(screen.getByRole("button", { name: "Generate notes" }));

    await waitFor(() =>
      expect(mocks.api.createOutreach).toHaveBeenCalledWith({
        person_name: "Amara Okafor",
        target_text: "Amara leads design at Northwind Studio.",
        goal: "",
      }),
    );
    expect(await screen.findByText("Shared context")).toBeInTheDocument();
  });

  it("tells the member to add a key in Settings on ai_key_missing", async () => {
    mocks.api.createOutreach.mockRejectedValue(
      new ApiError(409, "ai_key_missing", "No AI key is stored."),
    );
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("No outreach drafts yet");
    await user.type(screen.getByLabelText(/their about or profile text/i), "Amara leads design.");
    await user.click(screen.getByRole("button", { name: "Generate notes" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Add your AI provider key in Settings/i);
    expect(alert).toHaveTextContent(/Nothing was sent anywhere/i);
    expect(screen.getByRole("link", { name: "Go to Settings" })).toBeInTheDocument();
  });

  it("explains the rate limit clearly on a 429", async () => {
    mocks.api.createOutreach.mockRejectedValue(new ApiError(429, "rate_limited", "Too many"));
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("No outreach drafts yet");
    await user.type(screen.getByLabelText(/their about or profile text/i), "Amara leads design.");
    await user.click(screen.getByRole("button", { name: "Generate notes" }));

    expect(await screen.findByText(/reached the AI generation limit/i)).toBeInTheDocument();
  });

  it("shows the rejection reason when the AI output fails validation", async () => {
    mocks.api.createOutreach.mockRejectedValue(
      new ApiError(
        502,
        "ai_output_rejected",
        "The AI response did not meet the outreach rules.",
      ),
    );
    const user = userEvent.setup();

    renderPage();
    await screen.findByText("No outreach drafts yet");
    await user.type(screen.getByLabelText(/their about or profile text/i), "Amara leads design.");
    await user.click(screen.getByRole("button", { name: "Generate notes" }));

    expect(await screen.findByText(/did not meet the outreach rules/i)).toBeInTheDocument();
    expect(screen.queryByText(/Add your AI provider key/i)).not.toBeInTheDocument();
  });

  it("copies a note to the clipboard", async () => {
    mocks.api.listOutreach.mockResolvedValue({ total: 1, items: [makeOutreach()] });
    const user = userEvent.setup();
    const writeText = vi.spyOn(navigator.clipboard, "writeText");

    renderPage();
    await screen.findByText("Shared context");
    const firstCopy = screen.getAllByRole("button", { name: "Copy" })[0]!;
    await user.click(firstCopy);

    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(makeOutreach().notes[0]!.text),
    );
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
  });
});
