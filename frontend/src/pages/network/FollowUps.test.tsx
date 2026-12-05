import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../../lib/api";
import { makeConnection } from "../../test/fixtures";
import { FollowUps } from "./FollowUps";

const mocks = vi.hoisted(() => ({
  api: {
    followUps: vi.fn(),
  },
}));

vi.mock("../../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/api")>();
  return { ...actual, api: mocks.api };
});

function renderFollowUps() {
  return render(
    <MemoryRouter>
      <FollowUps />
    </MemoryRouter>,
  );
}

describe("Follow-ups page", () => {
  beforeEach(() => {
    mocks.api.followUps.mockReset();
  });

  it("shows each suggestion with the reason it is there", async () => {
    mocks.api.followUps.mockResolvedValue({
      window: "this_week",
      items: [
        {
          connection: makeConnection(),
          reasons: [{ code: "follow_up_due", detail: "2026-02-03", days: null }],
        },
      ],
    });

    renderFollowUps();

    expect(await screen.findByText("Ada Lovelace")).toBeInTheDocument();
    expect(screen.getByText("Follow up due Feb 3, 2026")).toBeInTheDocument();
    expect(mocks.api.followUps).toHaveBeenCalledWith("this_week");
  });

  it("switches windows and explains an empty overdue list", async () => {
    const user = userEvent.setup();
    mocks.api.followUps.mockResolvedValue({ window: "overdue", items: [] });

    renderFollowUps();
    await screen.findByText("Nothing due this week");

    await user.click(screen.getByRole("tab", { name: "Overdue" }));

    expect(mocks.api.followUps).toHaveBeenLastCalledWith("overdue");
    expect(await screen.findByText("No overdue follow-ups")).toBeInTheDocument();
  });

  it("shows the rate-limit state instead of an error dump", async () => {
    mocks.api.followUps.mockRejectedValue(
      new ApiError(429, "rate_limited", "Too many requests."),
    );

    renderFollowUps();

    expect(await screen.findByText("Taking a short break")).toBeInTheDocument();
  });
});
