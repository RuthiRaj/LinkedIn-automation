import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../lib/api";
import { makeArtifact, makeJobDetail, makeProfile } from "../../test/fixtures";
import { JobDetail } from "./JobDetail";

const mocks = vi.hoisted(() => ({
  api: {
    getJob: vi.fn(),
    getProfile: vi.fn(),
    updateJob: vi.fn(),
    generateArtifact: vi.fn(),
    deleteJob: vi.fn(),
  },
}));

vi.mock("../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/api")>();
  return { ...actual, api: mocks.api };
});

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/app/jobs/job-1"]}>
      <Routes>
        <Route path="/app/jobs/:jobId" element={<JobDetail />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Job detail page", () => {
  beforeEach(() => {
    mocks.api.getJob.mockReset().mockResolvedValue(makeJobDetail());
    mocks.api.getProfile.mockReset().mockResolvedValue(makeProfile());
    mocks.api.updateJob.mockReset();
    mocks.api.generateArtifact.mockReset();
    mocks.api.deleteJob.mockReset();
  });

  it("shows extracted skills and the job description", async () => {
    renderDetail();

    expect(await screen.findByRole("heading", { name: "Senior Product Engineer" })).toBeInTheDocument();
    expect(screen.getByText("TypeScript")).toBeInTheDocument();
    expect(screen.getByLabelText(/paste or edit the description/i)).toHaveValue(
      makeJobDetail().jd_text,
    );
  });

  it("renders a draft with explicit gaps and a copy button, never a send button", async () => {
    mocks.api.getJob.mockResolvedValue(
      makeJobDetail({
        status: "applied",
        artifacts: [makeArtifact()],
      }),
    );

    renderDetail();

    expect(await screen.findByText(/Gaps — requested but not in your profile/i)).toBeInTheDocument();
    expect(
      screen.getByText("Kubernetes (requested, not in your profile)"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send/i })).not.toBeInTheDocument();
  });

  it("generates a new draft version from the stored profile", async () => {
    const artifact = makeArtifact({ id: "artifact-2", version: 2 });
    mocks.api.generateArtifact.mockResolvedValue(artifact);
    const user = userEvent.setup();

    renderDetail();
    await screen.findByRole("heading", { name: "Senior Product Engineer" });

    await user.selectOptions(screen.getByLabelText(/draft type/i), "resume_bullets");
    await user.click(screen.getByRole("button", { name: "Generate draft" }));

    await waitFor(() =>
      expect(mocks.api.generateArtifact).toHaveBeenCalledWith("job-1", { type: "resume_bullets" }),
    );
    expect(await screen.findByText("v2")).toBeInTheDocument();
  });

  it("explains the rate limit clearly on a 429", async () => {
    mocks.api.generateArtifact.mockRejectedValue(
      new ApiError(429, "rate_limited", "Too many requests"),
    );
    const user = userEvent.setup();

    renderDetail();
    await screen.findByRole("heading", { name: "Senior Product Engineer" });
    await user.click(screen.getByRole("button", { name: "Generate draft" }));

    expect(await screen.findByText(/reached the AI generation limit/i)).toBeInTheDocument();
  });

  it("nudges the member to fill a profile before drafting", async () => {
    mocks.api.getProfile.mockResolvedValue(makeProfile({ summary: "", skills: [] }));

    renderDetail();

    expect(await screen.findByText(/Your profile is empty/i)).toBeInTheDocument();
  });

  it("labels a template fallback and points to Settings when AI had no key", async () => {
    mocks.api.getJob.mockResolvedValue(
      makeJobDetail({
        artifacts: [
          makeArtifact({
            generation_metadata: { generated_by: "template", ai_fallback: "ai_key_missing" },
          }),
        ],
      }),
    );

    renderDetail();

    expect(await screen.findByText(/this draft came from the saved template/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Add or check your AI key in Settings/i })).toBeInTheDocument();
  });

  it("surfaces a rejected AI draft instead of saving it", async () => {
    mocks.api.generateArtifact.mockRejectedValue(
      new ApiError(502, "ai_output_rejected", "The AI draft made claims your profile does not support."),
    );
    const user = userEvent.setup();

    renderDetail();
    await screen.findByRole("heading", { name: "Senior Product Engineer" });
    await user.click(screen.getByRole("button", { name: "Generate draft" }));

    expect(
      await screen.findByText(/made claims your profile does not support/i),
    ).toBeInTheDocument();
    expect(screen.getByText("Drafts (0)")).toBeInTheDocument();
  });

  it("offers the Settings link when the provider key is missing", async () => {
    mocks.api.generateArtifact.mockRejectedValue(
      new ApiError(409, "ai_key_missing", "No AI key is stored."),
    );
    const user = userEvent.setup();

    renderDetail();
    await screen.findByRole("heading", { name: "Senior Product Engineer" });
    await user.click(screen.getByRole("button", { name: "Generate draft" }));

    expect(await screen.findByText(/Add your AI provider key in Settings/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Settings" })).toBeInTheDocument();
  });
});
