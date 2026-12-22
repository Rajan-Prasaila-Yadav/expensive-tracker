import { expect, it } from "vitest";
import { cn } from "./utils";

it("keeps unrelated classes and resolves conflicting spacing", () => {
  expect(cn("flex p-2", false, { hidden: false }, "p-4")).toBe("flex p-4");
});
