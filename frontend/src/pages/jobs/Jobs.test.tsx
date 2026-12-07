import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../lib/api";
import { makeJob } from "../../test/fixtures";
import { Jobs } from "./Jobs";

const mocks = vi.hoisted(() => ({
  api: {
    listJobs: vi.fn(),
    createJob: vi.fn(),
    updateJob: vi.fn(),
    deleteJob: vi.fn(),
  },
}));

vi.mock("../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/api")>();
  return { ...actual, api: mocks.api };
});

function renderJobs() {
  return render(
    <MemoryRouter>
      <Jobs />
    </MemoryRouter>,
  );
}

describe("Jobs page", () => {
  beforeEach(() => {
    mocks.api.listJobs.mockReset().mockResolvedValue({ total: 0, items: [] });
    mocks.api.createJob.mockReset();
    mocks.api.updateJob.mockReset();
    mocks.api.deleteJob.mockReset();
  });

  it("renders every kanban column", async () => {
    mocks.api.listJobs.mockResolvedValue({ total: 1, items: [makeJob()] });
    renderJobs();

    await screen.findByText("Senior Product Engineer");
    for (const label of ["Saved", "Applied", "Interview", "Offer", "Rejected"]) {
      expect(screen.getByRole("region", { name: `${label} column` })).toBeInTheDocument();
    }
  });

  it("shows an empty state with a starting action", async () => {
    renderJobs();

    expect(await screen.findByText("No job applications yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add your first job" })).toBeInTheDocument();
  });

  it("lists jobs in their status column", async () => {
    mocks.api.listJobs.mockResolvedValue({
      total: 1,
      items: [makeJob({ status: "interview", role_title: "Staff Engineer" })],
    });

    renderJobs();

    expect(await screen.findByText("Staff Engineer")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Interview column" })).toHaveTextContent(
      "Staff Engineer",
    );
    expect(mocks.api.listJobs).toHaveBeenCalledWith({ limit: 200, offset: 0 });
  });

  it("creates a job with the pasted description", async () => {
    mocks.api.createJob.mockResolvedValue(makeJob());
    const user = userEvent.setup();
    renderJobs();

    await screen.findByText("No job applications yet");
    await user.click(screen.getByRole("button", { name: "Add your first job" }));
    await user.type(screen.getByLabelText(/role title/i), "Senior Engineer");
    await user.type(screen.getByLabelText(/^company/i), "Northwind");
    await user.type(screen.getByLabelText(/job description/i), "TypeScript role");
    await user.click(screen.getByRole("button", { name: "Save job" }));

    await waitFor(() => expect(mocks.api.createJob).toHaveBeenCalledTimes(1));
    expect(mocks.api.createJob).toHaveBeenCalledWith(
      expect.objectContaining({
        role_title: "Senior Engineer",
        company: "Northwind",
        jd_text: "TypeScript role",
        extract: true,
      }),
    );
  });

  it("moves a job to another column", async () => {
    const job = makeJob({ status: "saved" });
    mocks.api.listJobs.mockResolvedValue({ total: 1, items: [job] });
    mocks.api.updateJob.mockResolvedValue({ ...job, status: "applied" });
    const user = userEvent.setup();

    renderJobs();
    await screen.findByText(job.role_title);

    await user.selectOptions(screen.getByLabelText(`Move ${job.role_title} to another column`), "applied");

    await waitFor(() =>
      expect(mocks.api.updateJob).toHaveBeenCalledWith(job.id, { status: "applied" }),
    );
  });

  it("shows the calm waking-up state when the list fails", async () => {
    mocks.api.listJobs.mockRejectedValue(new ApiError(503, "unavailable", "down"));

    renderJobs();

    expect(await screen.findByText("The server is waking up")).toBeInTheDocument();
  });
});
