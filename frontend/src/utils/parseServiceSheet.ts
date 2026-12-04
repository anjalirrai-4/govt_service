export interface ServiceSheetItem {
  text: string;
  isNotVerified: boolean;
  citations: number[];
}

export interface ServiceSheetSection {
  heading: string;
  kind:
    | "summary"
    | "department"
    | "documents"
    | "procedure"
    | "fees"
    | "forms"
    | "eligibility"
    | "other";
  items: ServiceSheetItem[];
}

export interface ParsedServiceSheet {
  title: string;
  sections: ServiceSheetSection[];
}

const NOT_VERIFIED_RE =
  /could not be verified from official sources|ಅಧಿಕೃತ ಮೂಲಗಳಿಂದ ಪರಿಶೀಲಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ/i;

function classifyHeading(heading: string): ServiceSheetSection["kind"] {
  const low = heading.toLowerCase();
  if (low.includes("direct answer") || low.includes("summary") || heading.includes("ನೇರ ಉತ್ತರ")) {
    return "summary";
  }
  if (low.includes("department") || heading.includes("ಇಲಾಖೆ")) return "department";
  if (low.includes("document") || heading.includes("ದಾಖಲೆ")) return "documents";
  if (low.includes("procedure") || heading.includes("ವಿಧಾನ")) return "procedure";
  if (low.includes("fee") || heading.includes("ಶುಲ್ಕ")) return "fees";
  if (low.includes("form") || low.includes("link") || heading.includes("ಅರ್ಜಿ")) return "forms";
  if (low.includes("eligib") || heading.includes("ಅರ್ಹತೆ")) return "eligibility";
  return "other";
}

function stripMarkdownWrapper(line: string): string {
  return line.replace(/^\*\*(.+)\*\*$/, "$1").trim();
}

function parseItemLine(raw: string, kind?: ServiceSheetSection["kind"]): ServiceSheetItem {
  let cleaned = raw
    .replace(/^[-*]\s+/, "")
    .replace(/^_(.+)_$/, "$1")
    .trim();
  if (kind === "procedure") {
    cleaned = cleaned.replace(/^(?:Step\s+\d+|\d+\.)\s*[:\-–]?\s*/i, "");
  }
  const isNotVerified = NOT_VERIFIED_RE.test(cleaned);
  const citations: number[] = [];
  const text = cleaned
    .replace(/\[(\d+)\]/g, (_, n: string) => {
      const idx = Number.parseInt(n, 10);
      if (!Number.isNaN(idx) && !citations.includes(idx)) {
        citations.push(idx);
      }
      return "";
    })
    .replace(/\s{2,}/g, " ")
    .trim();

  return { text, isNotVerified, citations };
}

export function parseServiceSheet(reply: string): ParsedServiceSheet | null {
  const lines = reply.split(/\r?\n/);
  let title = "";
  const sections: ServiceSheetSection[] = [];
  let current: ServiceSheetSection | null = null;
  let inSources = false;

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line) continue;

    if (/^\*\*.+\*\*$/.test(line)) {
      const heading = stripMarkdownWrapper(line);
      if (heading.toLowerCase() === "sources" || heading === "ಮೂಲಗಳು") {
        inSources = true;
        current = null;
        continue;
      }
      inSources = false;
      if (!title) {
        title = heading;
        continue;
      }
      current = {
        heading,
        kind: classifyHeading(heading),
        items: [],
      };
      sections.push(current);
      continue;
    }

    if (inSources) {
      continue;
    }

    if (current) {
      current.items.push(parseItemLine(line, current.kind));
    }
  }

  if (!title || sections.length === 0) {
    return null;
  }
  return { title, sections };
}
