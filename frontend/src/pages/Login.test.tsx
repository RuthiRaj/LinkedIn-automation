import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { Login } from "./Login";

const session = vi.hoisted(() => ({
  status: "anonymous" as const,
  me: null,
  config: { linkedin_configured: true },
  refresh: vi.fn(),
  signOut: vi.fn(),
}));

vi.mock("../lib/session", () => ({
  useSession: () => session,
}));

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Login />
    </MemoryRouter>,
  );
}

describe("Login page", () => {
  it("links to the API authorize route rather than posting credentials", () => {
    renderAt("/login");

    const link = screen.getByRole("link", { name: /continue with linkedin/i });
    expect(link).toHaveAttribute("href", "/api/v1/auth/linkedin/authorize");
  });

  it("explains a cancelled sign-in", () => {
    renderAt("/login?error=user_cancelled_login");

    expect(screen.getByRole("alert")).toHaveTextContent(/cancelled/i);
  });

  it("falls back to a generic message for an unknown error code", () => {
    renderAt("/login?error=something_new");

    expect(screen.getByRole("alert")).toHaveTextContent(/try again/i);
  });

  it("states that LinkedIn does not verify identity", () => {
    renderAt("/login");

    expect(screen.getByText(/does not verify your identity/i)).toBeInTheDocument();
  });
});
