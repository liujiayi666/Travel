import { render, screen } from "@testing-library/react";
import { beforeAll, describe, expect, it } from "vitest";

import { MessageContent } from "./MessageContent";
import scrollbarStyles from "@/shared/styles/scrollbar.module.css";

beforeAll(async () => {
  await import("./AssistantMarkdown");
});

describe("MessageContent", () => {
  it("renders assistant markdown structure and preserves single line breaks", async () => {
    render(
      <MessageContent
        role="assistant"
        content={[
          "## 杭州三日行程",
          "",
          "第一天：西湖",
          "第二天：灵隐寺",
          "",
          "- 上午散步",
          "- 下午喝茶",
          "",
          "> 雨天优先安排室内活动",
          "",
          "```ts",
          "const days = 3;",
          "```",
          "",
          "| 天数 | 安排 |",
          "| --- | --- |",
          "| 1 | 西湖 |",
        ].join("\n")}
      />,
    );

    expect(
      await screen.findByRole("heading", { name: "杭州三日行程" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("list")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(
      screen.getByText(
        (_, element) =>
          element?.tagName === "P" &&
          element.textContent?.includes("第一天：西湖") === true,
      ),
    ).toHaveTextContent("第二天：灵隐寺");
    const codeBlock = screen
      .getByText("const days = 3;")
      .closest("pre");
    expect(codeBlock).toHaveClass(scrollbarStyles.scrollbar);
    expect(screen.getByRole("table")).toHaveClass(
      scrollbarStyles.scrollbar,
    );
  });

  it("keeps user content as plain text instead of markdown", () => {
    const { container } = render(
      <MessageContent
        role="user"
        content={"第一天\n- 这不是列表"}
      />,
    );

    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    expect(container.firstElementChild?.textContent).toBe(
      "第一天\n- 这不是列表",
    );
  });

  it("does not turn raw html into executable dom", async () => {
    const { container } = render(
      <MessageContent
        role="assistant"
        content={"<script>alert('unsafe')</script>"}
      />,
    );

    await screen.findByText("<script>alert('unsafe')</script>");
    expect(container.querySelector("script")).toBeNull();
    expect(container).toHaveTextContent("<script>alert('unsafe')</script>");
  });
});
