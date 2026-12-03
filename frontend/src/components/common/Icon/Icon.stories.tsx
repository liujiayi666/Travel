import type { Meta, StoryObj } from "@storybook/react-vite";

import composeIconUrl from "../../../../assets/icons/compose.svg?url";
import { Icon } from "./Icon";

const meta = {
  title: "UI/Icon",
  component: Icon,
  parameters: {
    layout: "centered",
  },
  args: {
    src: composeIconUrl,
    size: "md",
  },
} satisfies Meta<typeof Icon>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const Sizes: Story = {
  render: () => (
    <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
      <Icon src={composeIconUrl} size="sm" data-testid="icon-sm" />
      <Icon src={composeIconUrl} size="md" data-testid="icon-md" />
      <Icon src={composeIconUrl} size="lg" data-testid="icon-lg" />
    </div>
  ),
};
