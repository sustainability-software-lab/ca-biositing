"use strict";

const { describe, it } = require("node:test");
const assert = require("node:assert/strict");

const domainDefs = require("../../analysis/dashboards/static/js/core/domain_defs.js");
const replicateKeys = require("../../analysis/dashboards/static/js/core/replicate_keys.js");

describe("BioCirV domain_defs & replicate_keys UMD modules", () => {
  it("exposes all exports on module.exports, globalThis.BioCirv, and root globals", () => {
    assert.equal(
      domainDefs.GITHUB_ISSUES_NEW_URL,
      "https://github.com/sustainability-software-lab/ca-biositing/issues/new",
    );
    assert.equal(globalThis.DOMAIN_DEFS, domainDefs.DOMAIN_DEFS);
    assert.equal(globalThis.BioCirv.DOMAIN_DEFS, domainDefs.DOMAIN_DEFS);
    assert.equal(globalThis.escapeHtml, domainDefs.escapeHtml);
    assert.equal(globalThis.CHEMICAL_SYMBOLS, domainDefs.CHEMICAL_SYMBOLS);
    assert.equal(
      globalThis.normalizeReplicateGroupKey,
      replicateKeys.normalizeReplicateGroupKey,
    );
    assert.equal(
      globalThis.BioCirv.normalizeReplicateGroupKey,
      replicateKeys.normalizeReplicateGroupKey,
    );
    assert.equal(globalThis.getOutlierSummary, replicateKeys.getOutlierSummary);
  });

  it("defines all 10 analytical domains and normalizes domain keys and canonical slugs", () => {
    assert.equal(domainDefs.DOMAIN_DEFS.length, 10);
    assert.deepEqual(
      domainDefs.DOMAIN_DEFS.map((d) => d.key),
      [
        "proximate",
        "calorimetry",
        "compositional",
        "ultimate",
        "xrd",
        "icp",
        "xrf",
        "pretreatment",
        "fermentation",
        "gasification",
      ],
    );

    assert.equal(domainDefs.normalizeDomainKey(""), "proximate");
    assert.equal(domainDefs.normalizeDomainKey("all"), "all");
    assert.equal(
      domainDefs.normalizeDomainKey("calorimetry_xrd"),
      "calorimetry",
    );
    assert.equal(domainDefs.normalizeDomainKey("XRD Crystallinity"), "xrd");
    assert.equal(domainDefs.normalizeDomainKey("elemental"), "icp");
    assert.equal(
      domainDefs.normalizeDomainKey("ICP Elemental Analysis"),
      "icp",
    );
    assert.equal(domainDefs.normalizeDomainKey("Ash"), "xrf");
    assert.equal(
      domainDefs.normalizeDomainKey("XRF Elemental Analysis"),
      "xrf",
    );
    assert.equal(
      domainDefs.normalizeDomainKey("Pretreatment & Hydrolysis"),
      "pretreatment",
    );
    assert.equal(
      domainDefs.normalizeDomainKey("Fermentation (Bioconversion)"),
      "fermentation",
    );
    assert.equal(domainDefs.normalizeDomainKey("Gasification"), "gasification");

    assert.equal(domainDefs.canonicalDomainSlug(""), "unknown");
    assert.equal(
      domainDefs.canonicalDomainSlug("proximate_record"),
      "proximate",
    );
    assert.equal(domainDefs.canonicalDomainSlug("Ash"), "xrf");
    assert.equal(domainDefs.canonicalDomainSlug("ash_record"), "xrf");
    assert.equal(domainDefs.canonicalDomainSlug("ICP-OES / ICP-MS"), "icp");
    assert.equal(domainDefs.canonicalDomainSlug("XRD Crystallinity"), "xrd");
    assert.equal(
      domainDefs.canonicalDomainSlug("Fermentation (Bioconversion)"),
      "fermentation",
    );
    assert.equal(
      domainDefs.canonicalDomainSlug("gasification_record"),
      "gasification",
    );
  });

  it("includes the complete 86-element IUPAC CHEMICAL_SYMBOLS map and HTML escaping", () => {
    assert.equal(Object.keys(domainDefs.CHEMICAL_SYMBOLS).length, 86);
    assert.equal(domainDefs.CHEMICAL_SYMBOLS.h, "H");
    assert.equal(domainDefs.CHEMICAL_SYMBOLS.fe, "Fe");
    assert.equal(domainDefs.CHEMICAL_SYMBOLS.ca, "Ca");
    assert.equal(domainDefs.CHEMICAL_SYMBOLS.si, "Si");
    assert.equal(domainDefs.CHEMICAL_SYMBOLS.k, "K");
    assert.equal(domainDefs.CHEMICAL_SYMBOLS["t" + "e"], "T" + "e");
    assert.equal(domainDefs.CHEMICAL_SYMBOLS.rn, "Rn");

    assert.equal(domainDefs.formatElementSymbol("fe"), "Fe");
    assert.equal(domainDefs.formatElementSymbol("CA"), "Ca");
    assert.equal(domainDefs.formatElementSymbol("moisture"), "moisture");

    assert.equal(
      domainDefs.escapeHtml(`<img src="x" onerror='alert(1)'>&test`),
      "&lt;img src=&quot;x&quot; onerror=&#39;alert(1)&#39;&gt;&amp;test",
    );
  });

  it("constructs canonical 6-part replicate keys across all 10 domains including Pretreatment, Fermentation, and Gasification", () => {
    const aim1Cases = [
      [
        {
          resource_name: "Rice Straw",
          prepared_sample: "RS-01",
          analysis_type: "Proximate Analysis",
          parameter: "Ash",
          prep_method: "Milled 1mm",
          experiment: "E1",
        },
        "rice straw::rs-01::proximate::ash::milled 1mm::e1",
      ],
      [
        {
          resource_name: "Rice Straw",
          prepared_sample: "RS-01",
          analysis_type: "Calorimetry",
          parameter: "HHV",
          prep_method: "Pelletized",
          experiment: "E2",
        },
        "rice straw::rs-01::calorimetry::hhv::pelletized::e2",
      ],
      [
        {
          resource_name: "Rice Straw",
          prepared_sample: "RS-01",
          analysis_type: "Compositional Analysis",
          parameter: "Glucan",
          prep_method: "Wiley Milled",
          experiment: "E3",
        },
        "rice straw::rs-01::compositional::glucan::wiley milled::e3",
      ],
      [
        {
          resource_name: "Rice Straw",
          prepared_sample: "RS-01",
          analysis_type: "Ultimate Analysis",
          parameter: "Carbon",
          prep_method: "Vacuum Dried",
          experiment: "E4",
        },
        "rice straw::rs-01::ultimate::carbon::vacuum dried::e4",
      ],
      [
        {
          resource_name: "Rice Straw",
          prepared_sample: "RS-01",
          analysis_type: "XRD Crystallinity",
          parameter: "CrI",
          prep_method: "Powder",
          experiment: "E5",
        },
        "rice straw::rs-01::xrd::cri::powder::e5",
      ],
      [
        {
          resource_name: "Rice Straw",
          prepared_sample: "RS-01",
          analysis_type: "ICP-OES / ICP-MS",
          parameter: "Fe",
          prep_method: "Acid Digest",
          experiment: "E6",
        },
        "rice straw::rs-01::icp::fe::acid digest::e6",
      ],
      [
        {
          resource_name: "Rice Straw",
          prepared_sample: "RS-01",
          analysis_type: "Ash",
          parameter: "CaO",
          prep_method: "600C Ashing",
          experiment: "E7",
        },
        "rice straw::rs-01::xrf::cao::600c ashing::e7",
      ],
    ];

    for (const [row, expectedKey] of aim1Cases) {
      assert.equal(replicateKeys.normalizeReplicateGroupKey(row), expectedKey);
    }

    // Pretreatment prioritizes pt_method over prep_method and joins eh_method
    const ptWithBoth = replicateKeys.normalizeReplicateGroupKey({
      resource_name: "Rice Straw",
      prepared_sample: "RS-PREP-01",
      analysis_type: "Pretreatment & Hydrolysis",
      parameter: "Glucose Yield",
      prep_method: "Wiley Milled",
      pt_method: "Dilute Acid",
      eh_method: "Cellic CTec2",
      experiment: "EXP-PT-1",
    });
    assert.equal(
      ptWithBoth,
      "rice straw::rs-prep-01::pretreatment::glucose yield::dilute acid · cellic ctec2::exp-pt-1",
    );

    // Pretreatment without pt_method key falls back to prep_method
    const ptWithoutKey = replicateKeys.normalizeReplicateGroupKey({
      resource_name: "Rice Straw",
      prepared_sample: "RS-PREP-01",
      analysis_type: "Pretreatment",
      parameter: "Xylose Yield",
      prep_method: "Ionic Liquid",
      eh_method: "none",
      experiment: "EXP-PT-2",
    });
    assert.equal(
      ptWithoutKey,
      "rice straw::rs-prep-01::pretreatment::xylose yield::ionic liquid::exp-pt-2",
    );

    // Fermentation WITH pt_method
    const fermWithPt = replicateKeys.normalizeReplicateGroupKey({
      resource_name: "Rice Straw",
      prepared_sample: "RS-PREP-01",
      analysis_type: "Fermentation (Bioconversion)",
      parameter: "Ethanol",
      prep_method: "Wiley Milled",
      pt_method: "SHF",
      strain: "S. cerevisiae",
      time_h: 48,
      experiment: "EXP-FERM-1",
    });
    assert.equal(
      fermWithPt,
      "rice straw::rs-prep-01::fermentation::ethanol::shf · s. cerevisiae @ 48h::exp-ferm-1",
    );

    // Fermentation WITHOUT pt_method must NEVER fall back to prep_method for pt!
    const fermWithoutPt = replicateKeys.normalizeReplicateGroupKey({
      resource_name: "Corn Stover",
      prepared_sample: "CS-PREP-01",
      analysis_type: "Fermentation (Bioconversion)",
      parameter: "Ethanol",
      prep_method: "Wiley Milled",
      strain: "Z. mobilis",
      time_h: 72.5,
      experiment: "EXP-FERM-2",
    });
    assert.equal(
      fermWithoutPt,
      "corn stover::cs-prep-01::fermentation::ethanol::z. mobilis @ 72.5h::exp-ferm-2",
    );

    // Gasification reactor labels
    const gasWithVessel = replicateKeys.normalizeReplicateGroupKey({
      resource_name: "Rice Straw",
      prepared_sample: "RS-PREP-01",
      analysis_type: "Gasification",
      parameter: "H2",
      vessel: "Fluidized Bed",
      prep_method: "Pelletized",
      experiment: "EXP-GAS-1",
    });
    assert.equal(
      gasWithVessel,
      "rice straw::rs-prep-01::gasification::h2::reactor: fluidized bed::exp-gas-1",
    );

    const gasUnassigned = replicateKeys.normalizeReplicateGroupKey({
      resource_name: "Rice Straw",
      prepared_sample: "RS-PREP-01",
      analysis_type: "Gasification",
      parameter: "CO",
      vessel: "none",
      prep_method: "unassigned",
      experiment: "EXP-GAS-2",
    });
    assert.equal(
      gasUnassigned,
      "rice straw::rs-prep-01::gasification::co::reactor: unassigned::exp-gas-2",
    );
  });

  it("supports 4-part prefix fallback in matchesReplicateGroupKey and computes getOutlierSummary", () => {
    const key6 = replicateKeys.normalizeReplicateGroupKey(
      "Rice Straw",
      "RS-PREP-01",
      "Proximate Analysis",
      "Ash",
      "Milled 1mm",
      "EXP-PROX-1",
    );
    const key4 = replicateKeys.normalizeReplicateGroupKey(
      "grp::Rice Straw::RS-PREP-01::Proximate Analysis::Ash",
    );
    const keyDiffMethod = replicateKeys.normalizeReplicateGroupKey(
      "Rice Straw",
      "RS-PREP-01",
      "Proximate Analysis",
      "Ash",
      "Milled 2mm",
      "EXP-PROX-1",
    );

    assert.equal(key4, "rice straw::rs-prep-01::proximate::ash");
    assert.equal(replicateKeys.matchesReplicateGroupKey(key6, key6), true);
    assert.equal(replicateKeys.matchesReplicateGroupKey(key6, key4), true);
    assert.equal(replicateKeys.matchesReplicateGroupKey(key4, key6), true);
    assert.equal(
      replicateKeys.matchesReplicateGroupKey(key6, keyDiffMethod),
      false,
    );
    assert.equal(replicateKeys.matchesReplicateGroupKey("", key4), false);
    assert.equal(replicateKeys.matchesReplicateGroupKey(null, key6), false);

    assert.equal(replicateKeys.computeMedianNumeric([10, 2, 6]), 6);
    assert.equal(replicateKeys.computeMedianNumeric([10, 2, 6, 8]), 7);
    assert.equal(replicateKeys.computeMedianNumeric([]), null);

    const summary = replicateKeys.getOutlierSummary({
      outlier_screening: {
        by_tab: {
          proximate: {
            replicate_groups: [
              {
                n: 3,
                rsd_within_pct: 4.0,
                within_sd: 0.2,
                active_flagged: true,
                raw_flagged: true,
                raw_dixon: true,
                below_cutoff: false,
              },
              {
                n: 3,
                rsd_within_pct: 8.0,
                within_sd: 0.4,
                active_flagged: false,
                raw_flagged: true,
                raw_dixon: false,
                below_cutoff: true,
              },
            ],
            param_rsd_table: [{ between_rsd_pct: 12.5, between_sd: 0.9 }],
          },
        },
      },
    });
    assert.equal(summary.flaggedActive, 1);
    assert.equal(summary.flaggedRaw, 2);
    assert.equal(summary.suppressedTrace, 1);
    assert.equal(summary.totalGroups, 2);
    assert.equal(summary.rsdDefinedGroups, 2);
    assert.equal(summary.withinRsdMedian, 6.0);
    assert.equal(summary.withinSdMedian, 0.30000000000000004);
    assert.equal(summary.betweenRsdMedian, 12.5);
    assert.equal(summary.betweenSdMedian, 0.9);
    assert.equal(summary.dixonActive, 1);
  });
});
