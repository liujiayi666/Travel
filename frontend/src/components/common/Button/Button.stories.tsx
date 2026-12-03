import type { Meta, StoryObj } from "@storybook/react-vite";
import { fn } from "storybook/test";
import { MemoryRouter } from "react-router";

import composeIconUrl from "../../../../assets/icons/compose.svg?url";
import { Button } from "./Button";
import { ButtonLink } from "./ButtonLink";
import type { ButtonSize, ButtonVariant } from "./types";

const meta = {
  title: "UI/Button",
  component: Button,
  parameters: {
    layout: "centered",
  },
  args: {
    children: "New Chat",
    iconSrc: composeIconUrl,
    onClick: fn(),
  },
} satisfies Meta<typeof Button>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const Variants: Story = {
  render: () => {
    const variants: readonly ButtonVariant[] = [
      "primary",
      "secondary",
      "ghost",
      "danger",
    ];
    const sizes: readonly ButtonSize[] = ["sm", "md", "lg"];

    return (
      <div style={{ display: "grid", gap: 20 }}>
        {sizes.map((size) => (
          <div
            key={size}
            style={{ display: "flex", alignItems: "center", gap: 12 }}
          >
            {variants.map((variant) => (
              <Button
                key={variant}
                variant={variant}
                size={size}
                iconSrc={composeIconUrl}
              >
                {variant}
              </Button>
            ))}
          </div>
        ))}
      </div>
    );
  },
};

export const NavigationLink: Story = {
  render: () => (
    <MemoryRouter>
      <ButtonLink
        to="/chat"
        variant="ghost"
        size="lg"
        state="selected"
        iconSrc={composeIconUrl}
        aria-current="page"
      >
        New Chat
      </ButtonLink>
    </MemoryRouter>
  ),
};
