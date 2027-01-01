import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DemoControls } from "../src/components/DemoControls";
import { IncidentTimeline } from "../src/components/IncidentTimeline";
import { WakeUpBanner } from "../src/components/WakeUpBanner";
import { api } from "../src/api/client";

describe("WakeUpBanner", () => {
  it("shows waking message when backend is sleeping", () => {
    render(<WakeUpBanner status="waking" elapsedSec={12} onRetry={() => {}} />);
    expect(screen.getByRole("status")).toHaveTextContent(/Waking up server/i);
    expect(screen.getByRole("status")).toHaveTextContent("12s");
  });

  it("shows retry button when offline", async () => {
    const onRetry = vi.fn();
    render(<WakeUpBanner status="offline" elapsedSec={120} onRetry={onRetry} />);
    await userEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});

describe("IncidentTimeline", () => {
  it("renders events and empty state", () => {
    const { rerender } = render(<IncidentTimeline events={[]} />);
    expect(screen.getByText(/No timeline events/i)).toBeInTheDocument();

    rerender(
      <IncidentTimeline
        events={[
          {
            id: 1,
            ts: "2027-01-01T12:00:00Z",
            kind: "alert_received",
            message: "DemoServiceDown fired",
            data: {},
          },
        ]}
      />,
    );
    expect(screen.getByText("DemoServiceDown fired")).toBeInTheDocument();
  });
});

describe("DemoControls", () => {
  it("triggers break endpoint and shows feedback", async () => {
    const spy = vi.spyOn(api, "demoBreakService").mockResolvedValue({
      action: "break",
      target: "web-api",
      message: "[SIM] broken",
      simulated: true,
    });
    const onDone = vi.fn();
    render(
      <DemoControls
        services={[
          {
            name: "web-api",
            container_name: "selfheal-web-api",
            status: "running",
            healthy: true,
            detail: "ok",
            last_checked: "2027-01-01T12:00:00Z",
            simulated: true,
            permanently_broken: false,
          },
        ]}
        onActionDone={onDone}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: /Break web-api/i }));
    expect(spy).toHaveBeenCalledWith("web-api");
    expect(await screen.findByText("[SIM] broken")).toBeInTheDocument();
    expect(onDone).toHaveBeenCalledOnce();
    spy.mockRestore();
  });
});
