import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, request, setCsrfToken } from "./api";

type FetchMock = ReturnType<typeof vi.fn>;

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("api client", () => {
  let fetchMock: FetchMock;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    setCsrfToken(null);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("always sends cookies", async () => {
    fetchMock.mockResolvedValue(jsonResponse(200, { environment: "dev" }));

    await api.config();

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe("include");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/config");
  });

  it("omits the CSRF header on reads", async () => {
    setCsrfToken("token-value");
    fetchMock.mockResolvedValue(jsonResponse(200, {}));

    await api.me();

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(headers.get("X-CSRF-Token")).toBeNull();
  });

  it("sends the CSRF header on writes", async () => {
    setCsrfToken("token-value");
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await api.logout();

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(headers.get("X-CSRF-Token")).toBe("token-value");
    expect(init.method).toBe("POST");
  });

  it("returns undefined for 204", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(api.logout()).resolves.toBeUndefined();
  });

  it("turns a problem+json error into an ApiError", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(403, { title: "csrf_failed", detail: "Refresh the page and try again." }),
    );

    await expect(api.logout()).rejects.toMatchObject({
      name: "ApiError",
      status: 403,
      code: "csrf_failed",
    });
  });

  it("reports an unreachable server as a network error", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));

    const error = await api.me().catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("network_error");
    expect((error as ApiError).status).toBe(0);
  });

  it("tolerates a non-JSON error body", async () => {
    fetchMock.mockResolvedValue(new Response("<html>oops</html>", { status: 502 }));

    await expect(api.config()).rejects.toMatchObject({ status: 502, code: "request_failed" });
  });

  it("lets the browser set the multipart boundary for FormData", async () => {
    fetchMock.mockResolvedValue(jsonResponse(200, {}));
    const form = new FormData();
    form.append("file", new Blob(["a,b\n"]), "Connections.csv");

    await request("/imports", { method: "POST", body: form });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    // A hard-coded application/json here would break the CSV upload.
    expect(headers.get("Content-Type")).toBeNull();
  });

  it("posts outreach text to the documented route with CSRF", async () => {
    setCsrfToken("token-value");
    fetchMock.mockResolvedValue(jsonResponse(201, { id: "outreach-1", notes: [], follow_ups: [] }));

    await api.createOutreach({
      person_name: "Amara Okafor",
      target_text: "Amara leads design at Northwind.",
      goal: "Ask about hiring.",
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(url).toBe("/api/v1/outreach");
    expect(init.method).toBe("POST");
    expect(headers.get("X-CSRF-Token")).toBe("token-value");
    expect(JSON.parse(String(init.body))).toMatchObject({
      person_name: "Amara Okafor",
      target_text: "Amara leads design at Northwind.",
      goal: "Ask about hiring.",
    });
  });
});
