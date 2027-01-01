import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../src/api/client";
import { DashboardPage } from "../src/pages/DashboardPage";

const mockConfig = {
  mode: "demo",
  provider: "simulation",
  simulated: true,
  version: "1.0.0",
  recovery_cooldown_seconds: 30,
  max_recovery_attempts: 2,
};

describe("DashboardPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders error state when services fetch fails", async () => {
    vi.spyOn(api, "listServices").mockRejectedValue(new Error("Backend down"));
    vi.spyOn(api, "getMetricsSummary").mockResolvedValue({
      ts: "2027-01-01T12:00:00Z",
      cpu_percent: 20,
      memory_percent: 40,
      disk_percent: 30,
      demo_volume_percent: 35,
      services_up: 0,
      services_total: 0,
      simulated: true,
    });
    vi.spyOn(api, "getMetricsSeries").mockResolvedValue({
      minutes: 30,
      points: [],
      simulated: true,
    });
    vi.spyOn(api, "getStats").mockResolvedValue({
      total_incidents: 0,
      open_incidents: 0,
      recovered_incidents: 0,
      escalated_incidents: 0,
      resolved_incidents: 0,
      observed_incidents: 0,
      tickets_created: 0,
      success_rate: null,
      mttr_seconds: null,
      recent_recoveries: [],
      simulated: true,
    });
    vi.spyOn(api, "listIncidents").mockResolvedValue({
      items: [],
      total: 0,
      limit: 8,
      offset: 0,
    });

    render(
      <MemoryRouter>
        <DashboardPage config={mockConfig} />
      </MemoryRouter>,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("Backend down");
  });

  it("renders empty states when no services or incidents exist", async () => {
    vi.spyOn(api, "listServices").mockResolvedValue([]);
    vi.spyOn(api, "getMetricsSummary").mockResolvedValue({
      ts: "2027-01-01T12:00:00Z",
      cpu_percent: 15,
      memory_percent: 30,
      disk_percent: 25,
      demo_volume_percent: 30,
      services_up: 0,
      services_total: 0,
      simulated: true,
    });
    vi.spyOn(api, "getMetricsSeries").mockResolvedValue({
      minutes: 30,
      points: [],
      simulated: true,
    });
    vi.spyOn(api, "getStats").mockResolvedValue({
      total_incidents: 0,
      open_incidents: 0,
      recovered_incidents: 0,
      escalated_incidents: 0,
      resolved_incidents: 0,
      observed_incidents: 0,
      tickets_created: 0,
      success_rate: null,
      mttr_seconds: null,
      recent_recoveries: [],
      simulated: true,
    });
    vi.spyOn(api, "listIncidents").mockResolvedValue({
      items: [],
      total: 0,
      limit: 8,
      offset: 0,
    });

    render(
      <MemoryRouter>
        <DashboardPage config={mockConfig} />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/No services configured/i)).toBeInTheDocument();
    expect(screen.getByText(/No incidents yet/i)).toBeInTheDocument();
  });
});
