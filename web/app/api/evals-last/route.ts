import fs from "fs";
import path from "path";
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export function GET() {
  const file = path.join(process.cwd(), "..", "evals", "last.json");
  try {
    const raw = fs.readFileSync(file, "utf8");
    return new NextResponse(raw, {
      headers: { "Content-Type": "application/json; charset=utf-8" },
    });
  } catch {
    return NextResponse.json(
      { error: "evals/last.json not found yet" },
      { status: 404 },
    );
  }
}