"use strict";

const { describe, it } = require("node:test");
const assert = require("node:assert/strict");

const dateFilters = require("../../analysis/dashboards/static/js/core/date_and_filters.js");

describe("BioCirV date_and_filters UMD module", () => {
  it("normalizes filter token arrays from Arrays, Sets, and comma-separated strings", () => {
    assert.equal(dateFilters.DEFAULT_FILTER_START_DATE, "2024-01-01");
    assert.equal(dateFilters.DEFAULT_PICKER_START_DATE, "2024-01-01");

    assert.deepEqual(dateFilters.normalizeFilterTokenArray(null), []);
    assert.deepEqual(dateFilters.normalizeFilterTokenArray("all"), []);
    assert.deepEqual(
      dateFilters.normalizeFilterTokenArray(
        " Rice Straw , CORN STOVER, all, rice straw , ",
      ),
      ["rice straw", "corn stover"],
    );
    assert.deepEqual(
      dateFilters.normalizeFilterTokenArray(
        new Set(["Ash", "Moisture", "ASH"]),
      ),
      ["ash", "moisture"],
    );
  });

  it("normalizes date ranges, strips non-ISO inputs, and auto-orders inverted ranges", () => {
    assert.deepEqual(dateFilters.normalizeDateRange("", ""), {
      from: "",
      to: "",
      hasFilter: false,
    });
    assert.deepEqual(
      dateFilters.normalizeDateRange("2025-01-15T08:30:00Z", "2025-12-31"),
      {
        from: "2025-01-15",
        to: "2025-12-31",
        hasFilter: true,
      },
    );
    // Inverted range auto-swaps (Issue #515)
    assert.deepEqual(
      dateFilters.normalizeDateRange("2026-04-01", "2026-02-01"),
      {
        from: "2026-02-01",
        to: "2026-04-01",
        hasFilter: true,
      },
    );
    assert.deepEqual(
      dateFilters.normalizeDateRange("not-a-date", "2025-06-01"),
      {
        from: "",
        to: "2025-06-01",
        hasFilter: true,
      },
    );
  });

  it("filters records across collected, run, and any date basis including inverted and undated cases", () => {
    const datedRecord = {
      record_id: "rec-1",
      collected_date: "2024-11-15",
      exp_date: "2025-02-10",
      prep_date: "2025-01-20",
    };
    const undatedRecord = {
      record_id: "rec-2",
      collected_date: "Undated",
      exp_date: "Unrecorded",
      prep_date: "",
    };

    assert.equal(
      dateFilters.recordMatchesDateFilter(
        datedRecord,
        "collected",
        "2024-01-01",
        "2024-12-31",
      ),
      true,
    );
    assert.equal(
      dateFilters.recordMatchesDateFilter(
        datedRecord,
        "collected",
        "2025-01-01",
        "2025-12-31",
      ),
      false,
    );
    assert.equal(
      dateFilters.recordMatchesDateFilter(
        datedRecord,
        "run",
        "2025-02-01",
        "2025-02-28",
      ),
      true,
    );
    // Inverted range still matches
    assert.equal(
      dateFilters.recordMatchesDateFilter(
        datedRecord,
        "run",
        "2025-02-28",
        "2025-02-01",
      ),
      true,
    );
    // Undated record excluded when filter active, included when filter empty
    assert.equal(
      dateFilters.recordMatchesDateFilter(
        undatedRecord,
        "any",
        "2024-01-01",
        "2025-12-31",
      ),
      false,
    );
    assert.equal(
      dateFilters.recordMatchesDateFilter(undatedRecord, "any", "", ""),
      true,
    );
  });
});
