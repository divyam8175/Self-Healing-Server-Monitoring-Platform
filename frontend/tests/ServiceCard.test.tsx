import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ServiceCard } from "../src/components/ServiceCard";

describe("ServiceCard", () => {
  it("displays healthy service and simulated tag", () => {
    render(
      <ServiceCard
        service={{
          name: "web-api",
          container_name: "selfheal-web-api",
          status: "running",
          healthy: true,
          detail: "[SIM] HTTP 200 OK",
          last_checked: "2027-01-01T12:00:00Z",
          simulated: true,
          permanently_broken: false,
        }}
      />,
    );
    expect(screen.getByText("web-api")).toBeInTheDocument();
    expect(screen.getByText("Healthy")).toBeInTheDocument();
    expect(screen.getByText("Simulated")).toBeInTheDocument();
  });

  it("displays Faulty status for permanently broken service", () => {
    render(
      <ServiceCard
        service={{
          name: "payment-worker",
          container_name: "selfheal-payment-worker",
          status: "crashloop",
          healthy: false,
          detail: "persistent fault",
          last_checked: "2027-01-01T12:00:00Z",
          simulated: false,
          permanently_broken: true,
        }}
      />,
    );
    expect(screen.getByText("Faulty")).toBeInTheDocument();
    expect(screen.queryByText("Simulated")).not.toBeInTheDocument();
  });
});
