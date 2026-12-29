export type Citation = { document: string; page: number; printed_page: string | null };

export type Answer = {
  found: boolean;
  text: string;
  citations: Citation[];
  value: number | null;
  unit: string | null;
  calculation: string | null;
  clarification: boolean;
};

export async function getDocuments(): Promise<string[]> {
  const response = await fetch("/api/info");
  if (!response.ok) throw new Error("The backend is not responding.");
  return (await response.json()).documents;
}

export async function ask(question: string): Promise<Answer> {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `The backend returned an error (${response.status}).`,
    );
  }
  return response.json();
}

export const pdfUrl = (c: Citation) =>
  `/api/documents/${encodeURIComponent(c.document)}#page=${c.page}`;

export const pageImageUrl = (c: Citation) =>
  `/api/documents/${encodeURIComponent(c.document)}/pages/${c.page}`;

/** `infosys_fy2025.pdf` -> `Infosys FY2024-25`. */
export function documentLabel(name: string): string {
  const match = /^([a-z]+)_fy(\d{4})\.pdf$/.exec(name);
  if (!match) return name;
  const end = Number(match[2]);
  const company = match[1][0].toUpperCase() + match[1].slice(1);
  return `${company} FY${end - 1}-${String(end % 100).padStart(2, "0")}`;
}

export function formatValue(value: number, unit: string): string {
  const number = value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  if (unit === "percent") return `${number}%`;
  if (unit === "rupees") return `₹${number}`;
  if (unit === "count" || unit === "other") return number;
  return `₹${number} ${unit}`;
}
