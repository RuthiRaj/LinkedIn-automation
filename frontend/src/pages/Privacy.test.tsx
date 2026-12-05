import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Privacy } from "./Privacy";

const session = vi.hoisted(() => ({
  config: null as null | { publish_enabled: boolean; ai_enabled: boolean },
}));

vi.mock("../lib/session", () => ({
  useSession: () => session,
}));

describe("Privacy page", () => {
  it("does not claim publishing when the deployment cannot publish", () => {
    session.config = { publish_enabled: false, ai_enabled: false };
    render(<Privacy />);

    expect(screen.getByText(/publishing is not enabled/i)).toBeInTheDocument();
    expect(screen.queryByText(/publish posts you explicitly approve/i)).not.toBeInTheDocument();
    expect(screen.getByText(/ai drafting is turned off/i)).toBeInTheDocument();
  });

  it("describes publishing and AI only when they are enabled", () => {
    session.config = { publish_enabled: true, ai_enabled: true };
    render(<Privacy />);

    expect(screen.getByText(/publish posts you explicitly approve/i)).toBeInTheDocument();
    expect(screen.getByText(/generated through the ai provider you choose/i)).toBeInTheDocument();
    expect(screen.getByText(/preview every post/i)).toBeInTheDocument();
  });

  it("states the retention policy truthfully", () => {
    session.config = { publish_enabled: false, ai_enabled: false };
    render(<Privacy />);

    expect(screen.getByText(/ai usage events are kept for 30 days/i)).toBeInTheDocument();
    expect(screen.getByText(/raw csv imports are discarded/i)).toBeInTheDocument();
  });
});
