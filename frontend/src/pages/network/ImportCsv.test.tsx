import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeImport } from "../../test/fixtures";
import { ImportCsv } from "./ImportCsv";

const mocks = vi.hoisted(() => ({
  api: {
    listImports: vi.fn(),
    importConnections: vi.fn(),
    deleteImport: vi.fn(),
  },
}));

vi.mock("../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/api")>();
  return { ...actual, api: mocks.api };
});

function renderImport() {
  return render(
    <MemoryRouter>
      <ImportCsv />
    </MemoryRouter>,
  );
}

describe("Import page", () => {
  beforeEach(() => {
    for (const fn of Object.values(mocks.api)) {
      fn.mockReset();
    }
    mocks.api.listImports.mockResolvedValue([]);
  });

  it("lists previous imports with their counts", async () => {
    mocks.api.listImports.mockResolvedValue([makeImport()]);

    renderImport();

    expect(await screen.findByText("Connections.csv")).toBeInTheDocument();
    expect(
      screen.getByText("395 imported · 4 duplicates · 1 skipped · 79 kB"),
    ).toBeInTheDocument();
  });

  it("uploads a CSV and reports what happened to each row", async () => {
    const user = userEvent.setup();
    const file = new File(["First Name,Last Name\nAda,Lovelace\n"], "Connections.csv", {
      type: "text/csv",
    });
    mocks.api.importConnections.mockResolvedValue(makeImport());
    // Initial load is empty; the refresh after upload shows the new import.
    mocks.api.listImports.mockResolvedValueOnce([]).mockResolvedValue([makeImport()]);

    renderImport();
    await screen.findByText("No imports yet");

    await user.upload(screen.getByLabelText("Connections.csv"), file);
    await user.click(screen.getByRole("button", { name: "Import" }));

    expect(mocks.api.importConnections).toHaveBeenCalledWith(file);
    expect(await screen.findByText("395 connections imported")).toBeInTheDocument();
    expect(screen.getByText("4 duplicates skipped")).toBeInTheDocument();
    expect(screen.getByText("Row 12: name is missing")).toBeInTheDocument();
  });

  it("requires the word DELETE before removing an import", async () => {
    const user = userEvent.setup();
    const record = makeImport();
    mocks.api.listImports.mockResolvedValue([record]);
    mocks.api.deleteImport.mockResolvedValue(undefined);

    renderImport();
    await screen.findByText("Connections.csv");

    await user.click(screen.getByRole("button", { name: /delete import connections\.csv/i }));

    const dialog = screen.getByRole("dialog");
    const confirmButton = within(dialog).getByRole("button", { name: /delete import/i });
    expect(confirmButton).toBeDisabled();

    await user.type(within(dialog).getByLabelText(/type delete to confirm/i), "DELETE");
    await user.click(confirmButton);

    expect(mocks.api.deleteImport).toHaveBeenCalledWith(record.id);
    expect(
      await screen.findByText(
        /deleted “Connections\.csv” and the 395 connections it created/i,
      ),
    ).toBeInTheDocument();
  });
});
