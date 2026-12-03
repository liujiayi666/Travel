import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import composeIconUrl from "../../../../assets/icons/compose.svg?url";
import { Icon } from "./Icon";

describe("Icon", () => {
  it("accepts native span props and merges contextual class names", () => {
    render(
      <Icon
        src={composeIconUrl}
        size="lg"
        className="contextual-icon"
        data-testid="icon"
      />,
    );

    const icon = screen.getByTestId("icon");
    expect(icon).toHaveClass("contextual-icon");
    expect(icon).toHaveAttribute("aria-hidden", "true");
    expect(icon).toHaveStyle({
      width: "var(--icon-size-lg)",
      height: "var(--icon-size-lg)",
    });
  });
});
