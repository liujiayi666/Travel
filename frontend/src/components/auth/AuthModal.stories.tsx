import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";

import { AuthModal } from "./AuthModal";

const meta = {
  title: "Auth/AuthModal",
  component: AuthModal,
  parameters: {
    layout: "centered",
  },
  args: {
    open: true,
    onClose: fn(),
    onLogin: async () => undefined,
    onRegister: async () => undefined,
  },
} satisfies Meta<typeof AuthModal>;

export default meta;
type Story = StoryObj<typeof meta>;

export const SignIn: Story = {};

export const CreateAccount: Story = {
  play: async () => {
    const dialog = await within(document.body).findByRole("dialog");
    const modal = within(dialog);

    await userEvent.click(
      modal.getByRole("button", { name: "Create an account" }),
    );
    await expect(
      await modal.findByRole("heading", {
        name: "Create your account",
      }),
    ).toBeVisible();
  },
};

export const ValidationError: Story = {
  play: async () => {
    const dialog = await within(document.body).findByRole("dialog");
    const modal = within(dialog);

    await userEvent.click(
      modal.getByRole("button", { name: "Sign in" }),
    );
    await expect(
      await modal.findByText("Invalid email address"),
    ).toBeVisible();
  },
};
