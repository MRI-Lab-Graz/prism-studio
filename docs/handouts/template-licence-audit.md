# Licence audit of the instrument templates

*Prepared 14 November 2026 from the `Study.License`, `Study.LicenseID` and `Study.Source` fields of the 103 survey templates in `official/library/survey/`. This is an inventory and a reading of the statements as written; it is not legal advice. The statements are copied by us from PsyToolkit's survey library pages (scraped 2026-01-20); we have not checked them against the original publications.*

## Summary

| Tier | Templates | Count |
|---|---|---|
| A. Explicit grant or open licence, quoted from the authors' own page or paper | bpaq, cia, dass, ei, fs, rosenberg, spane, swls | 8 |
| B. "Can be used for research with acknowledgement", PsyToolkit's own wording, no quoted grant | aai, amas, aq10, bhps, bite, burnout, cabs, cns, cudos, dass21, ehi, gaene, gq6, hsc7, hsns, hsq, isc, mhc-sf, ncs-6, oci-r, piu, saam, saps, sbs-10, shyness, sos, zkpq | 27 |
| C. Hedged: "it seems that ... can be used" or the paper says nothing about use by others | agg-a, aiss, ard, bes, bes-alt, bfas, brcs, brs, bsas, ccms, ccss, cfs, cirens, csjas, cudq, dmq-r, erq, gad7, gas, gp, grit-s, gse, gsqs, gtps, hs, las, lies, loneliness-3, lot-r, lsrp, masi, maslow, mate, nmp-q, o-life, ohq, pci, phq9, pios, piuq, pnsmd, pss, pts, rei, rrs, scsr, sd3, sf-mjs, skep, smd, soc-3, spq, sses, swlls, tai5, trust, tsis, type-d, uplas, vast, webexec, wellbeing, who5 | 63 |
| D. Restrictive licence stated (non-commercial) | bfi-s | 1 |
| E. NOT VERIFIED: no licensing information found upstream | bis, sqs, tipi | 3 |
| F. Our own demo template | wellbeing-multi | 1 |

Of the 103 templates, `LicenseID` is `Other` for 102 and `CC-BY-4.0` for one; the two example templates for biometrics and biosample carry no licence fields at all.

## Findings that need a correction whatever you decide

- **`wellbeing` (WHO-5) is labelled `CC-BY-4.0`, but its statement is only the usual hedge** ("It seems that the WHO-5 can be used for research ..."). It is the only template with an open `LicenseID`, and nothing in the repository supports it. It should be `Other` with the verbatim statement, unless someone verifies the instrument's real licence.
- **`wellbeing-multi` is a demo** (`Source: https://example.org/prism/demo`, statement "Demo only", `LicenseID` `Other`). It should not ship as an official instrument.
- **The two example templates** (`biometrics-fitness`, `biosample-inflammation`) have no licence fields at all. They look like our own examples; that should be written down.

## What the statements do and do not say

- **They are about using the instrument, not about redistributing its wording.** Even tier A ("free to use without permission") grants use of the scale in research; none grants a third party the right to republish the items in a public repository under another licence. The same holds today for the templates in the public Studio repository.
- **Tier B and C are PsyToolkit's reading**, not a grant by the authors. Their own hedge ("it seems that") says so; Studio's `official/library/NOTICE.md` already states that this is not a licence.
- **BFI-S is CC BY-NC** (non-commercial), which is more restrictive than the specification repository's CC BY 4.0 and the code licence.
- **Three templates have no upstream statement** and are marked NOT VERIFIED.
- The upstream source for almost all templates is one third-party site (PsyToolkit, Gijsbert Stoet). Its own terms for redistributing the library content are not recorded in the repository.

## Options for the split (for your decision)

1. **Move the templates with a notice and no new grant.** `library/` in the specification repository is excluded from the CC BY 4.0 grant, keeps Studio's `NOTICE.md`, and every template keeps its verbatim `License` statement. Same status as today, in a second public repository.
2. **Move only tier A** (and our own demo), keep the rest private or remove it until verified. The specification repository then ships only templates whose authors said free use.
3. **Keep the instrument library in Studio and move only the IDs**: the specification repository gets the derived item and score IDs (identifiers and our own labels, no item wording) and the mappings; the templates with their wording stay where they are. The mappings then refer to IDs that the specification can still check.
4. **Clarify first:** write to the authors or to PsyToolkit for permission to redistribute, then decide.

Option 3 needs no licensing decision for the wording at all, at the price that the library and the recipes would not move. It is worth considering because the IDs, the recipes (our own work) and the mappings are what the specification and the reasoning layer need; the item wording is only needed for Studio's questionnaire features.

## Template by template

### A. Explicit grant or open licence, quoted from the authors' own page or paper

| Template | LicenseID | Statement (start) | Source |
|---|---|---|---|
| bpaq | Other | On page 453 of the Buss and Perry (1992) paper it states: "" No permission is needed if the questionnaire is used for research purposes. Users make up their own mimeograp | https://www.psytoolkit.org/survey-library/aggression-buss-perry.html |
| cia | Other | The article lists a http://creativecommons.org/licenses/by/3.0/ , which means that you can use the material in the paper in any medium or format. You must give appropriat | https://www.psytoolkit.org/survey-library/eating-cia.html |
| dass | Other | The DASS website states that the DASS is public domain and can be used electronically but that a reference to the DASS website needs to be included: www.psy.unsw.edu.au/d | https://www.psytoolkit.org/survey-library/depression-anxiety-stress-dass.html |
| ei | Other | The authors of the test (Schutte et al) state: "The authors permit free use of the scale for research and clinical purposes."(p.172). | https://www.psytoolkit.org/survey-library/emotional-intelligence.html |
| fs | Other | According to the web page of the authors , "the scale is copyrighted but you are free to use it without permission or charge by all professionals (researchers and practit | https://www.psytoolkit.org/survey-library/flourishing-scale.html |
| rosenberg | Other | The following statement can be found here : "" The scale may be used without explicit permission. The author’s family, however, would like to be kept informed of its use: | https://www.psytoolkit.org/survey-library/self-esteem-rosenberg.html |
| spane | Other | According to the web page of the authors , "the scale is copyrighted but you are free to use it without permission or charge by all professionals (researchers and practit | https://www.psytoolkit.org/survey-library/spane.html |
| swls | Other | On the SWLS website it says: "The scale is copyrighted but you are free to use it without permission or charge by all professionals (researchers and practitioners) as lon | https://www.psytoolkit.org/survey-library/satisfaction-with-life.html |

### B. "Can be used for research with acknowledgement", PsyToolkit's own wording, no quoted grant

| Template | LicenseID | Statement (start) | Source |
|---|---|---|---|
| aai | Other | The paper says that this inventory can be used by researchers and clinicians: "The AAI can be used as a tool for treatment planning and outcome measurement." (Veale et al | https://www.psytoolkit.org/survey-library/appearance-aai.html |
| amas | Other | The AMAS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Hopko et al., 2003 ). | https://www.psytoolkit.org/survey-library/math-anxiety-amas.html |
| aq10 | Other | The scale can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/short-autism-spectrum-quotient.html |
| bhps | Other | The BHPS be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/histrionic-bhps.html |
| bite | Other | The BITe can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Holtzman et al., 2015 ). | https://www.psytoolkit.org/survey-library/irritability-bite.html |
| burnout | Other | This scale can be used when acknowledging the original author and citing the paper by Richmond and colleages (2001). | https://www.psytoolkit.org/survey-library/teacher-burnout.html |
| cabs | Other | The CABS is free to use, but you need to acknowledge the authors and their research paper when writing about it ( see references ). | https://www.psytoolkit.org/survey-library/cabs.html |
| cns | Other | The CNS be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Mayer & McPherson Frantz, 2004 ). | https://www.psytoolkit.org/survey-library/connectedness-nature.html |
| cudos | Other | CUDOS can be used freely, but as with any scale you use, you always need to acknowledge the creators. | https://www.psytoolkit.org/survey-library/depression-cudos.html |
| dass21 | Other | This scale can be used as long as the website, the authors, and the papers are acknowledged. | https://www.psytoolkit.org/survey-library/dass21.html |
| ehi | Other | You can use this questionnaire, but you will need to cite both references listed at the bottom, as well as PsyToolkit. | https://www.psytoolkit.org/survey-library/handedness-ehi.html |
| gaene | Other | The GAENE can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Smith, Snyder, & Devereaux, 2016 ). | https://www.psytoolkit.org/survey-library/evolution-gaene.html |
| gq6 | Other | The scale can be used for research when citing and acknowledging the authors and their paper. | https://www.psytoolkit.org/survey-library/gratitude-gq6.html |
| hsc7 | Other | The HSC-7 can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/hypoglycemia-hsc7.html |
| hsns | Other | You can use the published scale, but you need to acknowledge and cite the original research (Hendin & Cheek, 1997) . | https://www.psytoolkit.org/survey-library/narcism-hsns.html |
| hsq | Other | You can use the HSQ scale, as long as you acknowledge and cite the paper by Rod Martin and colleages. | https://www.psytoolkit.org/survey-library/humor-hsq.html |
| isc | Other | The DSIS-C can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Tsukayama, Duckworth, & Kim, 2013 ). | https://www.psytoolkit.org/survey-library/impulsiveness-isc.html |
| mhc-sf | Other | The MHC-SF is copyrighted, but can be can be used for research when proper credit is given. This means that the work by Dr. C. Keyes needs to be acknowledged (see referen | https://www.psytoolkit.org/survey-library/mhc-sf.html |
| ncs-6 | Other | The need NCS-6 be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/need-for-cognition-ncs6.html |
| oci-r | Other | The survey can be used for research. You need to make sure you respect the copyright note in the paper, and acknowledge the authors and 2002 paper of Fao and colleagues ( | https://www.psytoolkit.org/survey-library/obsessiveness-oci-r.html |
| piu | Other | The PIU can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Morahan & Schumacher, 2000 ). | https://www.psytoolkit.org/survey-library/addiction-internet-piu.html |
| saam | Other | This scale was published in the Gillath et al. 2009 paper and can be used for research. As always, make sure the original study and authors are acknowledged. | https://www.psytoolkit.org/survey-library/attachment-saam.html |
| saps | Other | The SAPS be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Rice, Richardson, & Tueller, 2014 ). | https://www.psytoolkit.org/survey-library/perfectionism-saps.html |
| sbs-10 | Other | The SBS-10 can be used for research, but you need to acknowledge the authors and their research paper ( Jong et al., 2013 ). | https://www.psytoolkit.org/survey-library/supernatural-sbs.html |
| shyness | Other | This scale can be used, but the McCroskey paper needs to be acknowledged and cited. | https://www.psytoolkit.org/survey-library/shyness-mcss.html |
| sos | Other | The SOS be used for research, but you need to acknowledge the authors and their research paper(s) when writing about it ( Pagano et al., 2009, 2010, 2013 ). | https://www.psytoolkit.org/survey-library/alcohol-sobriety-sos.html |
| zkpq | Other | The shortened ZKPQ be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Aluja et al., 2006 ). | https://www.psytoolkit.org/survey-library/zkpq-50-cc.html |

### C. Hedged: "it seems that ... can be used" or the paper says nothing about use by others

| Template | LicenseID | Statement (start) | Source |
|---|---|---|---|
| agg-a | Other | The scale and items were presented in a journal and seemingly can be used by anyone for research purposes. | https://www.psytoolkit.org/survey-library/aggression-adolescents.html |
| aiss | Other | The Arnett paper (1994) does not state anything about the use of the scale by others. Therefore, it seems that you can use it for your own research project, as long as yo | https://www.psytoolkit.org/survey-library/sensation-seeking-aiss.html |
| ard | Other | The scale has been published in an academic journal ( see references ). It seems that it can be used for research given that the author and paper are acknowledged. Please | https://www.psytoolkit.org/survey-library/dominance-ard.html |
| bes-alt | Other | It seems that the BES can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/bes.html |
| bes | Other | It seems that BES can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/body-esteem-bes.html |
| bfas | Other | It seems that the BFAS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Andreassen et al, 2012 ). | https://www.psytoolkit.org/survey-library/addiction-bergen-facebook.html |
| brcs | Other | The BRCS is in the public domain and can be used for research and education as long as it is properly cited and as long as the authors are acknowledged ( Sinclair & Walls | https://www.psytoolkit.org/survey-library/resilience-brcs.html |
| brs | Other | The BRS can be used for research and education as long as it is properly cited and as long as the authors are acknowledged ( Smith et al., 2008 ). Various other resilienc | https://www.psytoolkit.org/survey-library/resilience-brs.html |
| bsas | Other | This scale has been published in an academic journal and it seems that it can be used in research, given that the relevant researchers and papers are acknowledged and cit | https://www.psytoolkit.org/survey-library/sexual-attitudes-scale-bsas.html |
| ccms | Other | It seems that the CCM-S can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Valko et al., 2008 ). | https://www.psytoolkit.org/survey-library/ccms-conscientiousness.html |
| ccss | Other | It seems that CCSS can be used for research, but you need to acknowledge the author and his research paper when writing about it ( Tang (1999) ). | https://www.psytoolkit.org/survey-library/coop-comp-ccss.html |
| cfs | Other | It seems that the CFS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Martin & Rubin, 1995 ). | https://www.psytoolkit.org/survey-library/flexibility-cfs.html |
| cirens | Other | It seems that the CIRENS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Ottoni et al., 2011 ). | https://www.psytoolkit.org/survey-library/chronotype-cirens.html |
| csjas | Other | It seems that the CSJAS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Lahtinen, 2024 ). | https://www.psytoolkit.org/survey-library/critical-social-justice-scale.html |
| cudq | Other | It seems that the the five need satisfaction measures can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Á | https://www.psytoolkit.org/survey-library/caffeine-cudq.html |
| dmq-r | Other | It seems that the DMQ-R be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/alcohol-dmq-r.html |
| erq | Other | The paper very clearly states that the items are under the copyright of the authors of the paper ( Gross & John, 2003 ). The test and other resources are on his website . | https://www.psytoolkit.org/survey-library/emotional-regulation-erq.html |
| gad7 | Other | It seems that the GAD-7 can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Spitzer et al., 2006 ). | https://www.psytoolkit.org/survey-library/anxiety-gad7.html |
| gas | Other | It seems that the Gaming Addiction Scale can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/addiction-gaming-gas.html |
| gp | Other | This survey seems to be allowed for use in research. As usual, acknowledge the author and cite the paper . | https://www.psytoolkit.org/survey-library/procrastination-gp.html |
| grit-s | Other | It seems that the short grit scale (Grit-S) can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Duckworth a | https://www.psytoolkit.org/survey-library/grit-short.html |
| gse | Other | It seems that the GSE can be used for research, but you need to acknowledge the authors and their research paper when writing about it, in particular the following: Schol | https://www.psytoolkit.org/survey-library/generalized-self-efficacy-gse.html |
| gsqs | Other | It seems that the GSQS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Meijman et al., 1990 ). | https://www.psytoolkit.org/survey-library/gsqs.html |
| gtps | Other | It seems that GPTS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Green et al., 2008 ). | https://www.psytoolkit.org/survey-library/paranoia-gpts.html |
| hs | Other | It seems that the HS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/healthy-selfishness.html |
| las | Other | This scale has been published in an academic journal and it seems that it can be used in research, given that the relevant researchers and papers are acknowledged and cit | https://www.psytoolkit.org/survey-library/love-styles-hendrick-sf.html |
| lies | Other | It seems that the Lying in Everyday Situations Scale can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Ha | https://www.psytoolkit.org/survey-library/everyday-lying.html |
| loneliness-3 | Other | It seems that the Three Item Scale of Loneliness (TILS) can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( | https://www.psytoolkit.org/survey-library/loneliness-tils.html |
| lot-r | Other | It seems that the LOT-R can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Scheier & Carver, 1992, 1994 ). | https://www.psytoolkit.org/survey-library/optimism-lotr.html |
| lsrp | Other | The scale was published in the Levenson et al. (1995) paper. It seems that it can be used for research when acknowledging the paper and authors. | https://www.psytoolkit.org/survey-library/psychopathy-lsrps.html |
| masi | Other | It seems that the MASI can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( McCarthy & Goffin, 2004 ). | https://www.psytoolkit.org/survey-library/masi.html |
| maslow | Other | It seems that the the five need satisfaction measures can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( R | https://www.psytoolkit.org/survey-library/maslow.html |
| mate | Other | It seems that the MATE be used for research, but you need to acknowledge the authors and their research papers when writing about it ( Rutlege & Warden, 1999; Rutledge &  | https://www.psytoolkit.org/survey-library/evolution-mate.html |
| nmp-q | Other | There are no reasons to assume that the NMP-Q cannot be used for research, as long as you make sure that you acknowledge the authors and their research paper when writing | https://www.psytoolkit.org/survey-library/nmp-q.html |
| o-life | Other | It seems that the short O-LIFE can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). Can I ask  | https://www.psytoolkit.org/survey-library/schizotypy-short-olife.html |
| ohq | Other | It seems that the OHQ can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/happiness-ohq.html |
| pci | Other | It seems that the PCI be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Stainton et al., 2000 ). | https://www.psytoolkit.org/survey-library/procrastination-pci.html |
| phq9 | Other | On the Kroenke et al. (2001, p.612) paper it states: "The development of the PHQ-9 was underwritten by an educational grant from Pfizer US Pharmaceuticals, New York, NY." | https://www.psytoolkit.org/survey-library/depression-phq.html |
| pios | Other | It seems that the PIOS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/scrupulosity-pios.html |
| piuq | Other | It seems that the PIUQ can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Demetrovics et al., 2008 ). | https://www.psytoolkit.org/survey-library/addiction-internet-piuq.html |
| pnsmd | Other | It seems that the PN-SMD can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Mattson & Rogge, 2013 ). | https://www.psytoolkit.org/survey-library/relationship-satisfaction-pnsmd.html |
| pss | Other | It seems that the PSS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/stress-pss.html |
| pts | Other | The scale is from the same paper from which the Flourishing Scale and the SPANE come from. Thus, you can assume that the PTS is copyrighted but you are free to use it wit | https://www.psytoolkit.org/survey-library/pts.html |
| rei | Other | It seems that the improved REI, described in Pacini and Epstein’s article (1999), can be used by researchers as long as the original paper and authors are acknowledged. | https://www.psytoolkit.org/survey-library/thinking-style-rei.html |
| rrs | Other | This score seems to be allowed to be used by researchers, given that the relevant work by Nolen-Hoeksma and colleagues is acknowledged and cited. | https://www.psytoolkit.org/survey-library/rumination.html |
| scsr | Other | It seems that the SCS-R can be used for research (it is published in a journal and the test is available via the first author’s webpage, but as always, you need to acknow | https://www.psytoolkit.org/survey-library/self-consciousness-scale-scsr.html |
| sd3 | Other | It seems that the the SD3 can be used for research , but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/short-dark-triad.html |
| sf-mjs | Other | This scale has been published in an academic journal (Elphinston et al., 2011) and it seems that it can be used for study and research as long as you acknowledge the auth | https://www.psytoolkit.org/survey-library/jealousy-sf-mjs.html |
| skep | Other | It seems that the SKEP can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Obermiller & Spangenberg, 1998 ) | https://www.psytoolkit.org/survey-library/skepticism-skep.html |
| smd | Other | It seems that the Social Media Disorder Scale can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Reference | https://www.psytoolkit.org/survey-library/social-media-disorder-scale.html |
| soc-3 | Other | It seems that the SOCS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( see references at bottom of page | https://www.psytoolkit.org/survey-library/spheres-of-control-scale.html |
| spq | Other | There are no clear reasons to assume that the SPQ cannot be used for research, but at the very least you need to acknowledge the authors and their research paper when wri | https://www.psytoolkit.org/survey-library/spider-fear-spq.html |
| sses | Other | The scale was published in the Journal of Personality and Social Psychology, 60 (see references below), and it seems anyone can use the scale for their own research proje | https://www.psytoolkit.org/survey-library/self-esteem-sses.html |
| swlls | Other | This scale was published in the paper by Neto (2005) and it appears that people can use it for research, given that the author is acknowledged and the paper cited. | https://www.psytoolkit.org/survey-library/love-satisfaction-swlls.html |
| tai5 | Other | It seems that the TAI-5 can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/tai5.html |
| trust | Other | It seems that the trust scale can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Rempel et al., 1985 ). | https://www.psytoolkit.org/survey-library/trust.html |
| tsis | Other | It seems that this scale can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Silvera et al., 2001 ). | https://www.psytoolkit.org/survey-library/social-intelligence-tsis.html |
| type-d | Other | It seems that the DS14 can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Denollet, 2005 ). | https://www.psytoolkit.org/survey-library/personality-d.html |
| uplas | Other | It seems that the UPLAS can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/loneliness-uplas.html |
| vast | Other | It seems that the VAST can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/vast.html |
| webexec | Other | It seems that the webexec can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( Buchanan et al., 2010 ). | https://www.psytoolkit.org/survey-library/webexec.html |
| wellbeing | CC-BY-4.0 | It seems that the WHO-5 can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/who5.html |
| who5 | Other | It seems that the WHO-5 can be used for research, but you need to acknowledge the authors and their research paper when writing about it ( References ). | https://www.psytoolkit.org/survey-library/who5.html |

### D. Restrictive licence stated (non-commercial)

| Template | LicenseID | Statement (start) | Source |
|---|---|---|---|
| bfi-s | Other | The BFI-S paper states the following. This article is distributed under the terms of the Creative Commons Attribution Noncommercial License which permits any noncommercia | https://www.psytoolkit.org/survey-library/big5-bfi-s.html |

### E. NOT VERIFIED: no licensing information found upstream

| Template | LicenseID | Statement (start) | Source |
|---|---|---|---|
| bis | Other | NOT VERIFIED: the upstream source page states no licensing information for this instrument. Verify with the original publication before use. | https://www.psytoolkit.org/survey-library/impulsiveness-barratt.html |
| sqs | Other | NOT VERIFIED: the upstream source page states no licensing information for this instrument. Verify with the original publication before use. | https://www.psytoolkit.org/survey-library/single-item-sleep-quality-scale.html |
| tipi | Other | NOT VERIFIED: the upstream source page states no licensing information for this instrument. Verify with the original publication before use. | https://www.psytoolkit.org/survey-library/big5-tipi.html |

### F. Our own demo template

| Template | LicenseID | Statement (start) | Source |
|---|---|---|---|
| wellbeing-multi | Other | Demo only | https://example.org/prism/demo |
