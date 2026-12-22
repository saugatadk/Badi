import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Markdown } from "./Markdown";

test("renders the formats that answers use", () => {
  const { container } = render(
    <Markdown text={"## Route\n**Dhunche to Bidur**\n- first `road_a`\n- second\n\n1. one\n2. two"} />,
  );
  expect(screen.getByRole("heading").textContent).toBe("Route");
  expect(container.querySelector("strong")?.textContent).toBe("Dhunche to Bidur");
  expect(container.querySelectorAll("ul li")).toHaveLength(2);
  expect(container.querySelectorAll("ol li")).toHaveLength(2);
  expect(container.querySelector("code")?.textContent).toBe("road_a");
});

test("shows HTML from field notes as text", () => {
  const note = "<img src=x onerror=alert(1)> **<script>x</script>**";
  const { container } = render(<Markdown text={note} />);
  expect(container.querySelector("img, script")).toBeNull();
  expect(container.textContent).toBe("<img src=x onerror=alert(1)> <script>x</script>");
});

test("leaves unmatched markers alone", () => {
  const { container } = render(<Markdown text={"a ** b ` c"} />);
  expect(container.textContent).toBe("a ** b ` c");
});
