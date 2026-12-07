import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeProfile } from "../test/fixtures";
import { Profile } from "./Profile";

const mocks = vi.hoisted(() => ({
  api: {
    getProfile: vi.fn(),
    updateProfile: vi.fn(),
  },
}));

vi.mock("../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/api")>();
  return { ...actual, api: mocks.api };
});

describe("Profile page", () => {
  beforeEach(() => {
    mocks.api.getProfile.mockReset().mockResolvedValue(makeProfile());
    mocks.api.updateProfile.mockReset().mockImplementation((payload) =>
      Promise.resolve({ ...makeProfile(), ...payload }),
    );
  });

  it("loads the stored profile into the form", async () => {
    render(<Profile />);

    expect(await screen.findByLabelText(/professional summary/i)).toHaveValue(
      "Product engineer focused on accessible interfaces.",
    );
    expect(screen.getByLabelText(/skills \(comma separated\)/i)).toHaveValue(
      "TypeScript, React, Accessibility",
    );
    expect(screen.getByDisplayValue("Product Engineer")).toBeInTheDocument();
  });

  it("saves edits as parsed skills and line-separated lists", async () => {
    const user = userEvent.setup();
    render(<Profile />);

    const summary = await screen.findByLabelText(/professional summary/i);
    await user.clear(summary);
    await user.type(summary, "Staff engineer.");
    const skills = screen.getByLabelText(/skills \(comma separated\)/i);
    await user.clear(skills);
    await user.type(skills, "Go, Rust ,  SQL");
    await user.click(screen.getByRole("button", { name: "Save profile" }));

    await waitFor(() => expect(mocks.api.updateProfile).toHaveBeenCalledTimes(1));
    expect(mocks.api.updateProfile).toHaveBeenCalledWith(
      expect.objectContaining({
        summary: "Staff engineer.",
        skills: ["Go", "Rust", "SQL"],
      }),
    );
    expect(await screen.findByText(/Profile saved/i)).toBeInTheDocument();
  });
});
