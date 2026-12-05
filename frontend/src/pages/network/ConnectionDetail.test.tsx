import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeConnectionDetail, hiringTag } from "../../test/fixtures";
import { ConnectionDetail } from "./ConnectionDetail";

const mocks = vi.hoisted(() => ({
  api: {
    getConnection: vi.fn(),
    listTags: vi.fn(),
    patchConnection: vi.fn(),
    setConnectionTags: vi.fn(),
    addNote: vi.fn(),
    deleteConnection: vi.fn(),
  },
}));

vi.mock("../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/api")>();
  return { ...actual, api: mocks.api };
});

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/app/network/conn-1"]}>
      <Routes>
        <Route path="/app/network/:connectionId" element={<ConnectionDetail />} />
        <Route path="/app/network" element={<p>Network list</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Connection detail page", () => {
  beforeEach(() => {
    for (const fn of Object.values(mocks.api)) {
      fn.mockReset();
    }
    mocks.api.listTags.mockResolvedValue([hiringTag]);
    mocks.api.getConnection.mockResolvedValue(
      makeConnectionDetail({
        notes: [
          {
            id: "note-1",
            body: "Met at the conference.",
            created_at: "2026-02-01T10:00:00Z",
          },
        ],
      }),
    );
  });

  it("shows the connection, its role and its notes", async () => {
    renderDetail();

    expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument();
    expect(screen.getByText("Founder · Analytical Engines")).toBeInTheDocument();
    expect(screen.getByText("Met at the conference.")).toBeInTheDocument();
  });

  it("saves the follow-up fields", async () => {
    const user = userEvent.setup();
    mocks.api.patchConnection.mockResolvedValue(
      makeConnectionDetail({
        last_contacted_on: "2026-02-10",
        next_follow_up_on: "2026-03-01",
        follow_up_note: "Ask about the new role",
      }),
    );

    renderDetail();
    await screen.findByText("Ada Lovelace");

    fireEvent.change(screen.getByLabelText("Last contacted"), {
      target: { value: "2026-02-10" },
    });
    fireEvent.change(screen.getByLabelText("Next follow-up"), {
      target: { value: "2026-03-01" },
    });
    await user.type(screen.getByLabelText(/why you want to follow up/i), "Ask about the new role");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(mocks.api.patchConnection).toHaveBeenCalledWith("conn-1", {
      last_contacted_on: "2026-02-10",
      next_follow_up_on: "2026-03-01",
      follow_up_note: "Ask about the new role",
    });
    expect(await screen.findByText("Saved")).toBeInTheDocument();
  });

  it("adds a note and shows it in the list", async () => {
    const user = userEvent.setup();
    mocks.api.addNote.mockResolvedValue({
      id: "note-2",
      body: "Great chat about the role.",
      created_at: "2026-02-02T09:00:00Z",
    });

    renderDetail();
    await screen.findByText("Ada Lovelace");

    await user.type(screen.getByLabelText(/add a note/i), "Great chat about the role.");
    await user.click(screen.getByRole("button", { name: "Add note" }));

    expect(mocks.api.addNote).toHaveBeenCalledWith("conn-1", "Great chat about the role.");
    expect(await screen.findByText("Great chat about the role.")).toBeInTheDocument();
  });

  it("removes a tag with the tag's own button", async () => {
    const user = userEvent.setup();
    mocks.api.getConnection.mockResolvedValue(
      makeConnectionDetail({ tags: [hiringTag] }),
    );
    mocks.api.setConnectionTags.mockResolvedValue([]);

    renderDetail();
    await screen.findByText("Ada Lovelace");

    await user.click(screen.getByRole("button", { name: "Remove tag Hiring" }));

    expect(mocks.api.setConnectionTags).toHaveBeenCalledWith("conn-1", []);
  });

  it("requires the word DELETE before deleting, then returns to the list", async () => {
    const user = userEvent.setup();
    mocks.api.deleteConnection.mockResolvedValue(undefined);

    renderDetail();
    await screen.findByText("Ada Lovelace");

    await user.click(screen.getByRole("button", { name: /delete ada lovelace/i }));

    const dialog = screen.getByRole("dialog");
    const confirmButton = within(dialog).getByRole("button", { name: /delete connection/i });
    expect(confirmButton).toBeDisabled();

    await user.type(within(dialog).getByLabelText(/type delete to confirm/i), "delete");
    expect(confirmButton).toBeEnabled();
    await user.click(confirmButton);

    expect(mocks.api.deleteConnection).toHaveBeenCalledWith("conn-1");
    expect(await screen.findByText("Network list")).toBeInTheDocument();
  });
});
