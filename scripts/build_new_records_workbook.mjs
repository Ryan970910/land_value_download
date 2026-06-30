import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const projectRoot = "D:/projects/land_value_download";
const outputDir = path.join(projectRoot, "outputs", "new_records_review");
const summaryPath = path.join(outputDir, "new_records_summary.json");
const workbookPath = path.join(outputDir, "nsw_land_value_new_records_review.xlsx");

const summary = JSON.parse(await fs.readFile(summaryPath, "utf8"));

function columnName(index) {
  let value = "";
  let current = index + 1;
  while (current > 0) {
    const remainder = (current - 1) % 26;
    value = String.fromCharCode(65 + remainder) + value;
    current = Math.floor((current - 1) / 26);
  }
  return value;
}

function rangeAddress(rowCount, colCount) {
  return `A1:${columnName(colCount - 1)}${rowCount}`;
}

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;

  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    const next = text[i + 1];
    if (inQuotes) {
      if (char === '"' && next === '"') {
        field += '"';
        i += 1;
      } else if (char === '"') {
        inQuotes = false;
      } else {
        field += char;
      }
      continue;
    }
    if (char === '"') {
      inQuotes = true;
    } else if (char === ",") {
      row.push(field);
      field = "";
    } else if (char === "\n") {
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else if (char !== "\r") {
      field += char;
    }
  }
  if (field.length > 0 || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

const workbook = Workbook.create();
const summarySheet = workbook.worksheets.add("Summary");
summarySheet.showGridLines = false;

summarySheet.getRange("A1:H1").merge();
summarySheet.getRange("A1").values = [["NSW Land Value New Records Review"]];
summarySheet.getRange("A1").format = {
  fill: "#1F4E79",
  font: { bold: true, color: "#FFFFFF", size: 14 },
};

summarySheet.getRange("A3:B7").values = [
  ["Generated at", summary.generated_at],
  ["Database", summary.database],
  ["Database user", summary.database_user],
  ["Database upload enabled", String(summary.database_upload_enabled)],
  ["Method", summary.method],
];
summarySheet.getRange("A3:A7").format = {
  fill: "#D9EAF7",
  font: { bold: true },
};
summarySheet.getRange("B7").format = { wrapText: true };

const summaryHeader = [
  "Layer ID",
  "Layer Name",
  "DB Table",
  "Pre-upload DB Count",
  "Pre-upload Max ObjectID",
  "ArcGIS Where",
  "Candidate Count",
  "New Count",
  "Uploaded",
  "Skipped",
  "Post-upload DB Count",
  "Post-upload Max ObjectID",
];
const summaryRows = summary.summaries.map((item) => [
  item.layer_id,
  item.layer_name,
  item.source_table,
  item.db_count,
  item.db_max_objectid,
  item.source_where,
  item.candidate_count,
  item.new_count,
  item.upload_inserted_rows,
  item.upload_skipped_rows,
  item.post_upload_db_count,
  item.post_upload_db_max_objectid,
]);
summarySheet.getRange("A10:L10").values = [summaryHeader];
summarySheet.getRangeByIndexes(10, 0, summaryRows.length, summaryHeader.length).values = summaryRows;
summarySheet.getRange("A10:L10").format = {
  fill: "#305496",
  font: { bold: true, color: "#FFFFFF" },
};
summarySheet.getRange(`D11:E${10 + summaryRows.length}`).format.numberFormat = "#,##0";
summarySheet.getRange(`G11:L${10 + summaryRows.length}`).format.numberFormat = "#,##0";
summarySheet.tables.add(`A10:L${10 + summaryRows.length}`, true, "NewRecordsSummary");
summarySheet.freezePanes.freezeRows(10);
summarySheet.getUsedRange().format.autofitColumns();
summarySheet.getRange("B7").format.columnWidth = 80;

const csvSheets = [
  ["Urban New", "nsw_land_valuation_urban_new_records.csv"],
  ["Semi New", "nsw_land_valuation_semi_new_records.csv"],
  ["Rural New", "nsw_land_valuation_rural_new_records.csv"],
];

for (const [sheetName, csvName] of csvSheets) {
  const csvText = await fs.readFile(path.join(outputDir, csvName), "utf8");
  const rows = parseCsv(csvText);
  const sheet = workbook.worksheets.add(sheetName);
  sheet.showGridLines = false;
  const rowCount = rows.length;
  const colCount = rows[0]?.length ?? 0;
  const usedAddress = rangeAddress(rowCount, colCount);
  const used = sheet.getRange(usedAddress);
  used.values = rows;
  const header = sheet.getRangeByIndexes(0, 0, 1, colCount);
  header.format = {
    fill: "#305496",
    font: { bold: true, color: "#FFFFFF" },
  };
  used.format.borders = { preset: "inside", style: "thin", color: "#D9E2F3" };
  if (rowCount > 1) {
    sheet.tables.add(usedAddress, true, `${sheetName.replace(/\s/g, "")}Table`);
  }
  sheet.freezePanes.freezeRows(1);
  used.format.autofitColumns();
}

const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "formula error scan",
});
console.log(errors.ndjson);

for (const sheetName of ["Summary", "Urban New", "Semi New", "Rural New"]) {
  const preview = await workbook.render({
    sheetName,
    range: sheetName === "Summary" ? "A1:L14" : "A1:H12",
    scale: 1,
    format: "png",
  });
  await fs.writeFile(
    path.join(outputDir, `${sheetName.replace(/\s/g, "_").toLowerCase()}_preview.png`),
    new Uint8Array(await preview.arrayBuffer()),
  );
}

const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(workbookPath);
console.log(workbookPath);
