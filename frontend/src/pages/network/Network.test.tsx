import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../lib/api";
import { makeConnection } from "../../test/fixtures";
import { Network } from "./Network";

const mocks = vi.hoisted(() => ({
  api: {
    listConnections: vi.fn(),
    listTags: vi.fn(),
  },
}));

vi.mock("../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/api")>();
  return { ...actual, api: mocks.api };
});

function renderNetwork() {
  return render(
    <MemoryRouter>
      <Network />
    </MemoryRouter>,
  );
}

describe("Network page", () => {
  beforeEach(() => {
    mocks.api.listTags.mockReset().mockResolvedValue([]);
    mocks.api.listConnections.mockReset();
  });

  it("lists connections with the default active/name query", async () => {
    mocks.api.listConnections.mockResolvedValue({
      items: [makeConnection()],
      next_cursor: null,
    });

    renderNetwork();

    expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument();
    expect(mocks.api.listConnections).toHaveBeenCalledWith(
      expect.objectContaining({ status: "active", sort: "name", limit: 25 }),
    );
  });

  it("points an empty network at the import screen", async () => {
    mocks.api.listConnections.mockResolvedValue({ items: [], next_cursor: null });

    renderNetwork();

    expect(await screen.findByText("No connections yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /import connections\.csv/i })).toHaveAttribute(
      "href",
      "/app/import",
    );
  });

  it("shows the waking-up state when the server cannot be reached", async () => {
    mocks.api.listConnections.mockRejectedValue(
      new ApiError(0, "network_error", "The server could not be reached."),
    );

    renderNetwork();

    expect(await screen.findByText("The server is waking up")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });

  it("passes the status filter to the API", async () => {
    mocks.api.listConnections.mockResolvedValue({ items: [], next_cursor: null });
    const user = userEvent.setup();

    renderNetwork();
    await screen.findByText("No connections yet");

    await user.selectOptions(screen.getByLabelText("Status"), "all");

    expect(mocks.api.listConnections).toHaveBeenLastCalledWith(
      expect.objectContaining({ status: "all" }),
    );
  });

  it("appends the next page when Load more is pressed", async () => {
    mocks.api.listConnections
      .mockResolvedValueOnce({
        items: [makeConnection()],
        next_cursor: "cursor-1",
      })
      .mockResolvedValueOnce({
        items: [
          makeConnection({
            id: "conn-2",
            first_name: "Grace",
            last_name: "Hopper",
            company: "US Navy",
          }),
        ],
        next_cursor: null,
      });
    const user = userEvent.setup();

    renderNetwork();
    await screen.findByText("Ada Lovelace");

    await user.click(screen.getByRole("button", { name: /load more/i }));

    expect(await screen.findByText("Grace Hopper")).toBeInTheDocument();
    expect(screen.getByText("Ada Lovelace")).toBeInTheDocument();
    expect(mocks.api.listConnections).toHaveBeenLastCalledWith(
      expect.objectContaining({ cursor: "cursor-1" }),
    );
  });
});
