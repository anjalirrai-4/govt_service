import { describe, expect, it } from "vitest";
import { parseServiceSheet } from "./parseServiceSheet";

describe("parseServiceSheet", () => {
  it("parses service title, sections, inline citations, and unverified notes", () => {
    const markdown = [
      "**Test Service A**",
      "",
      "**Concerned department**",
      "- Synthetic Licensing Division A [1]",
      "",
      "**Required documents**",
      "- Synthetic Identity Card [1]",
      "",
      "**Fees**",
      "- Could not be verified from official sources. Please confirm with the department / MCC office.",
      "",
      "**Sources**",
      "1. guide_a.pdf, p.1 - guide_a.pdf",
    ].join("\n");

    const parsed = parseServiceSheet(markdown);
    expect(parsed).not.toBeNull();
    expect(parsed?.title).toBe("Test Service A");
    expect(parsed?.sections).toHaveLength(3);
    expect(parsed?.sections[0].kind).toBe("department");
    expect(parsed?.sections[0].items[0].citations).toEqual([1]);
    expect(parsed?.sections[0].items[0].isNotVerified).toBe(false);
    expect(parsed?.sections[1].kind).toBe("documents");
    expect(parsed?.sections[2].kind).toBe("fees");
    expect(parsed?.sections[2].items[0].isNotVerified).toBe(true);
  });

  it("parses Direct answer summary section and strips duplicate Step prefix", () => {
    const markdown = [
      "**Birth certificate**",
      "",
      "**Direct answer**",
      "- For delays beyond 1 year, a Rs. 10 late fee and Judicial Magistrate order apply. [1]",
      "",
      "**Procedure**",
      "- Step 1: Visit the registrar office with affidavit. [1]",
      "",
      "**Sources**",
      "1. guide.pdf, p.1 - guide.pdf",
    ].join("\n");

    const parsed = parseServiceSheet(markdown);
    expect(parsed).not.toBeNull();
    expect(parsed?.sections[0].kind).toBe("summary");
    expect(parsed?.sections[1].kind).toBe("procedure");
    expect(parsed?.sections[1].items[0].text).toBe(
      "Visit the registrar office with affidavit."
    );
  });
});
