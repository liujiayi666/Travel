import { useEffect } from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, userEvent, waitFor, within } from "storybook/test";

import { useResponsiveNavigationStore } from "@/store/layout";
import { MobileNavigationToggle } from "./MobileNavigationToggle";

const MobileHarness = () => {
  const setLayoutMode = useResponsiveNavigationStore(
    (state) => state.setLayoutMode,
  );

  useEffect(() => {
    setLayoutMode("mobile");
    return () => setLayoutMode("desktop");
  }, [setLayoutMode]);

  return <MobileNavigationToggle />;
};

const meta = {
  title: "Chat/MobileNavigationToggle",
  component: MobileNavigationToggle,
  parameters: {
    layout: "centered",
  },
  render: () => <MobileHarness />,
} satisfies Meta<typeof MobileNavigationToggle>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Mobile: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    await waitFor(() =>
      expect(
        canvas.getByRole("button", { name: "Open navigation" }),
      ).toBeVisible(),
    );
    await userEvent.click(
      canvas.getByRole("button", { name: "Open navigation" }),
    );
    await waitFor(() =>
      expect(
        useResponsiveNavigationStore.getState().isOpen,
      ).toBe(true),
    );
  },
};
