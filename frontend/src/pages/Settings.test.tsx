import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeAIConfig, makeCredential, makeUsage } from "../test/fixtures";
import { Settings } from "./Settings";

const mocks = vi.hoisted(() => ({
  api: {
    getAIConfig: vi.fn(),
    getAICredential: vi.fn(),
    listAIUsage: vi.fn(),
    setAICredential: vi.fn(),
    deleteAICredential: vi.fn(),
  },
}));

vi.mock("../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/api")>();
  return { ...actual, api: mocks.api };
});

describe("Settings page", () => {
  beforeEach(() => {
    mocks.api.getAIConfig.mockReset().mockResolvedValue(makeAIConfig());
    mocks.api.getAICredential.mockReset().mockResolvedValue(null);
    mocks.api.listAIUsage.mockReset().mockResolvedValue([]);
    mocks.api.setAICredential.mockReset();
    mocks.api.deleteAICredential.mockReset();
  });

  it("shows the configured provider and models", async () => {
    render(<Settings />);

    expect(await screen.findByText("openai")).toBeInTheDocument();
    expect(screen.getByText("gpt-4o-mini")).toBeInTheDocument();
    expect(screen.getByLabelText(/^api key/i)).toBeInTheDocument();
  });

  it("never displays a saved key, only its hint", async () => {
    mocks.api.getAICredential.mockResolvedValue(makeCredential({ key_hint: "abcd" }));

    render(<Settings />);

    expect(await screen.findByText("abcd")).toBeInTheDocument();
    // No password field holds the raw key.
    const passwordInputs = document.querySelectorAll("input[type='password']");
    expect(passwordInputs.length).toBeGreaterThan(0);
    passwordInputs.forEach((input) => {
      expect((input as HTMLInputElement).value).toBe("");
    });
  });

  it("saves a key and shows only the hint afterwards", async () => {
    mocks.api.setAICredential.mockResolvedValue(makeCredential({ key_hint: "wxyz" }));
    const user = userEvent.setup();

    render(<Settings />);
    await screen.findByLabelText(/^api key/i);
    await user.type(screen.getByLabelText(/^api key/i), "sk-live-1234567890abcdef-wxyz");
    await user.click(screen.getByRole("button", { name: "Save key" }));

    await waitFor(() =>
      expect(mocks.api.setAICredential).toHaveBeenCalledWith("sk-live-1234567890abcdef-wxyz"),
    );
    expect(await screen.findByText("wxyz")).toBeInTheDocument();
    expect(screen.queryByText(/sk-live-1234567890abcdef-wxyz/)).not.toBeInTheDocument();
  });

  it("lists recent usage events", async () => {
    mocks.api.listAIUsage.mockResolvedValue([makeUsage({ feature: "interview_prep" })]);

    render(<Settings />);

    expect(await screen.findByText("interview_prep")).toBeInTheDocument();
    expect(screen.getByText("800 in / 320 out")).toBeInTheDocument();
    expect(screen.getByText("1450 ms")).toBeInTheDocument();
  });

  it("explains when AI is disabled on the deployment", async () => {
    mocks.api.getAIConfig.mockResolvedValue(makeAIConfig({ ai_enabled: false, provider: "none" }));

    render(<Settings />);

    expect(await screen.findByText(/AI drafting is turned off on this deployment/i)).toBeInTheDocument();
  });
});
