import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ModeBadge } from "../src/components/ModeBadge";

describe("ModeBadge", () => {
  it("renders DEMO MODE badge when simulated", () => {
    render(<ModeBadge simulated={true} provider="simulation" />);
    expect(screen.getByTestId("mode-badge")).toHaveTextContent(/DEMO MODE/i);
    expect(screen.getByTestId("mode-badge")).toHaveTextContent(/simulated/i);
  });

  it("renders LOCAL live Docker badge when not simulated", () => {
    render(<ModeBadge simulated={false} provider="docker" />);
    expect(screen.getByTestId("mode-badge")).toHaveTextContent(/LOCAL/i);
    expect(screen.getByTestId("mode-badge")).toHaveTextContent(/live Docker/i);
  });
});
