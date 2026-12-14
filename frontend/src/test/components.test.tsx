import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Badge, Progress } from "@/components/ui/badge";

describe("Badge", () => {
  it("renders its label", () => {
    render(<Badge tone="ok">Verified</Badge>);
    expect(screen.getByText("Verified")).toBeInTheDocument();
  });

  it("exposes progress semantics", () => {
    render(<Progress value={42} label="Working" />);
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "42");
    expect(screen.getByText("Working")).toBeInTheDocument();
  });
});
