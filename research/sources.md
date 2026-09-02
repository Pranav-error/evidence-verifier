# Sources

Everything researched on 2026-09-02. Each entry states what it established.

---

## Core papers — the thesis rests on these three

### DocForge-Bench — arXiv:2603.01433v2 (Mar 2026)
*A Comprehensive 0-shot Benchmark for Document Forgery Detection*
Zhao, Xia, Wei, Zhang, Mo, Zhang, Dai, Chen, Tao, Ren
https://arxiv.org/html/2603.01433v2

First unified **zero-shot** benchmark: 14 methods × 8 datasets, published weights, no domain
adaptation. **Established:** the bottleneck is *calibration, not discrimination* — Pixel-AUC
0.76–0.99 but Pixel-F1 < 0.05 at τ=0.5; Oracle-F1 2–10× higher; document tampering touches
0.27–4.17% of pixels vs 10–30% in natural-image benchmarks; tuning one threshold on N=10
in-domain images recovers 39–55% of the gap. No method reaches Pixel-F1 ≥ 0.3 on ≥ 6 datasets;
CAFTB-Net and TruFor tie at mean F1 = 0.34. Verdict: *"document forgery detection remains an
unsolved problem."*
**Also established — the gap this project fills:** *"No existing method handles visual,
textual, and structural forgery modalities simultaneously."* Plus: missing PDF forensics;
all eight datasets predate diffusion/LLM editing.

### AIForge-Doc — arXiv:2602.20569v1 (24 Feb 2026)
*A Benchmark for Detecting AI-Forged Tampering in Financial and Form Documents*
Wu, Xue, Yang, Chen, Huan, Zhou, Xu, Liang, Ren et al.
https://arxiv.org/html/2602.20569v1

4,061 diffusion-inpainted documents from CORD v2 (1,000 Indonesian receipts), WildReceipt
(1,696), SROIE (946), XFUND (419 forms, 7 languages). Gemini 2.5 Flash Image (89.6%) +
Ideogram v2 Edit (10.4%). Context-window inpainting for pixel-precise masks.
**Established — the headline number:** TruFor AUC **0.751** (vs 0.96 traditional), DocTamper
AUC **0.563** (vs 0.98 in-distribution), GPT-4o zero-shot **0.509** (random). SOTA detectors
are *"blind"* to diffusion inpainting because it produces statistically consistent pixels with
no compression seam or cloning signature.

### GPT4o-Receipt — arXiv:2603.11442v2 (24 Mar 2026)
*A Dataset and Human Study for AI-Generated Document Forensics*
Yan Zhang, Simiao Ren, et al.
https://arxiv.org/html/2603.11442v2

1,235 receipts: 935 GPT-4o-generated across 159 merchant categories, 300 authentic.
**Established — the visual–arithmetic asymmetry:** arithmetic errors are the *dominant*
forensic signal, in **97.2%** of AI receipts; humans cannot perceive them (F1 0.852,
recall 0.770, FPR 0.120) despite the largest visual discrimination gap (1.87 points).
MLLM results: Claude Sonnet 4 F1 **0.975**; Gemini 2.5 Flash 0.890 (FPR 0.023); Grok 4 0.873
(FPR 0.903); GPT-5 Nano 0.685; LLaMA 4 Scout 0.204.

---

## Supporting forensics literature

| Source | Established |
|---|---|
| [Can Multi-modal (reasoning) LLMs detect document manipulation? — arXiv:2508.11021](https://arxiv.org/abs/2508.11021) | Top M-LLMs generalise well zero-shot but hallucinate, overthink, flag untampered regions, and cannot combine low-level statistical features to localise. Model size correlates weakly with accuracy |
| [DocTamper — CVPR 2023](https://openaccess.thecvf.com/content/CVPR2023/papers/Qu_Towards_Robust_Tampered_Text_Detection_in_Document_Image_New_Dataset_CVPR_2023_paper.pdf) · [repo](https://github.com/qcf-568/DocTamper) | ~170k tampered doc images, EN+ZH, pixel masks. **Licence blocks use** — see `docs/05-corpus.md` |
| [TruFor — arXiv:2212.10957](https://arxiv.org/pdf/2212.10957) | Transformer fusing RGB content with a learned noise-sensitive fingerprint |
| [IML-ViT — arXiv:2307.14863](https://arxiv.org/abs/2307.14863) | ViT benchmark paradigm: high-res capacity, multi-scale features, edge supervision |
| [ForensicHub — arXiv:2505.11003](https://arxiv.org/pdf/2505.11003) | Unified all-domain fake-image benchmark & codebase (fine-tuning oriented, unlike DocForge-Bench) |
| [FASA — arXiv:2604.12341](https://arxiv.org/html/2604.12341) | Frequency-aware semantic alignment; outperforms CAT-Net, TruFor, MaskCLIP across generators |
| CAT-Net | RGB + DCT to capture compression artifacts |
| Mesorch | Mesoscopic view — parallel CNNs + Transformers, multi-scale orchestration |
| [A Technique for the Detection of PDF Tampering or Forgery — arXiv:2507.00827](https://arxiv.org/pdf/2507.00827) | Academic anchor for L3. xref-table forensics: intact/modified/inconclusive verdicts |
| [Agentic AI Microservice Framework for Deepfake and Document Fraud Detection in KYC — arXiv:2601.06241](https://arxiv.org/abs/2601.06241) | Agentic KYC fraud pipeline (Jan 2026) |
| [CFD-Agent — arXiv:2509.18405](https://arxiv.org/pdf/2509.18405) | VLM + MLLM check-field detection agent, for check fraud / KYC |
| [Field-Localized Forgery Detection for Digital Identity Documents — arXiv:2605.09089](https://arxiv.org/pdf/2605.09089) | Field-level ID document forgery |

**Cross-dataset generalisation failure** — detectors drop **100% → 47%** and **99% → 50%**
off-distribution. Causes: method-specific learning (overfits the generation technique's
textural errors), generator structural differences, domain gaps.

**PDF forensics mechanics** — PDF is incremental: each edit appends a revision without erasing
the prior one. Multiple `%%EOF` markers, multiple `xref` sections, or a trailer with `/Prev`
mean the file was saved more than once. `Producer` / `Creator` / `CreationDate` / `ModDate` /
XMP are strong fraud signals. Tools: `pdfid.py`, `qpdf`. **Shadow attacks** are well-formed,
standard-compliant incremental updates — the known limitation.

---

## Calibration and interpretability

| Source | Established |
|---|---|
| [Conformal Risk Control — arXiv:2208.02814](https://arxiv.org/pdf/2208.02814) (upd. Jun 2025) | Extends conformal prediction to control the expected value of any monotone loss |
| [Conformal Selective Prediction with General Risk Control — arXiv:2603.24704](https://arxiv.org/html/2603.24704v1) | SCRC: two-stage — filter uncertain inputs, then build conformal sets for accepted ones |
| [Joint Finite-Sample Certificate for Adaptive Selective Conformal Risk Control — arXiv:2606.08517](https://arxiv.org/pdf/2606.08517) | Finite-sample certificates |
| Conformal Abstention / CAP | Abstention formalised as controlling risk below a user-specified tolerance while minimising abstention rate |
| [Financial Fraud Detection Using Explainable AI — arXiv:2505.10050](https://arxiv.org/abs/2505.10050) | The field standard: XGBoost/LightGBM/CatBoost stacking + **post-hoc SHAP** |
| [EBM for Claim Severity and Frequency in Car Insurance — arXiv:2503.21321](https://arxiv.org/pdf/2503.21321) | EBM used in insurance — but **no** prior work applies an intrinsically interpretable GAM to *forensic* features for document fraud |

---

## Market data — the "why now"

### Global
- **AppZen:** AI-generated share of fake receipts **0% (Mar 2025) → 70.8% (mid-May 2026)**;
  crossover April 2026. Template-based fakes fell from 95–100% to 29%. 1,471 AI receipts from
  745 employees at 174 companies, $148,143 claimed, over the 12 months to 15 May 2026.
  **Median claim $32** — consistent with staying under auto-approval thresholds. One Fortune 10
  company: 142 employees across 22 countries, 340 receipts, $34,953.
- Document deepfakes were **11.9%** of 2025 deepfake fraud; projected to grow **3,892%** in 2026
- **LexisNexis:** 244% rise in digital document forgery during 2025
- **Entrust 2025 Identity Fraud Report:** digital forgeries were **57.46%** of document fraud in 2024
- 14% of September 2025 expense fraud involved AI-generated receipts

### India
Fake GST **Input Tax Credit** detected by central tax authorities:

| FY | Cases | Amount |
|---|---|---|
| FY 2024 | 9,190 | ₹36,373.36 crore |
| FY 2025 | 15,283 | ₹58,772.51 crore |
| **FY 2026** | **30,162** | **₹74,782 crore** |

Cases **more than doubled** year over year. Razorpay's own blog: **58% of payment fraud in
India** is linked to faulty identity verification during merchant onboarding.

---

## Razorpay — products, APIs, open source

| Source | Established |
|---|---|
| [Disputes API entity](https://razorpay.com/docs/api/disputes/entity/) | Fields, statuses, phases, evidence types, **PDF/PNG/JPG only**, `respond_by` deadline |
| [Disputes dashboard docs](https://razorpay.com/docs/payments/disputes/dashboard/) | Contest flow; accepting deducts balance → `lost`; **no test-mode dispute simulation** |
| [Thirdwatch acquisition](https://razorpay.com/blog/thirdwatch-acquisition-rto-fraud-ecommerce/) | Razorpay's first acquisition (2019). Real-time RTO/COD fraud AI; COD RTO rates 30–40% |
| Shashank Kumar post — [x.com/shashank_kr/status/2041168327939432616](https://x.com/shashank_kr/status/2041168327939432616) | Dispute Auto-Responder in Agent Studio. ⚠️ **403 on fetch — wording from search summaries only** |
| [razorpay-mcp-server](https://github.com/razorpay/razorpay-mcp-server) | Official Go MCP server, 230★, remote at `mcp.razorpay.com`, ~45 tools. **Zero dispute tools** |
| [razorpay/ifsc](https://github.com/razorpay/ifsc) | **MIT**, 393★. RBI NEFT/RTGS + NPCI member lists. npm/gem/composer/Docker + `ifsc.razorpay.com` |
| [razorpay/ai-playbook](https://github.com/razorpay/ai-playbook) | Public org-wide AI curriculum, v0.61 alpha, updated 2026-08-13. Claude Code skills + MCP |
| [razorpay/blade](https://github.com/razorpay/blade) | Their design system, TypeScript, 648★ |
| Engineering blog / talks | Stack: PHP, Python/Django, Java, Go, C++. Go for high-concurrency data infra. Monolith → microservices, transaction outbox pattern |

**Razorpay acquisitions:** Thirdwatch (2019, RTO fraud AI), PoshVine (2021, loyalty), Curlec
(2022, Malaysia), IZealiant (2022, bank payments tech), Ezetap (2022, $200M, offline/POS),
BillMe (2023, digital invoicing — 4,000+ merchants).

---

## GST e-invoicing mechanics

- Signed QR is **JWT/JWS**: signature parameters, data, signature
- Payload carries supplier GSTIN, buyer GSTIN, invoice number, date, invoice value, HSN, IRN,
  and the IRP's digital signature
- IRP validates submitted data, assigns a **64-character IRN** (a SHA-256 digest), attaches the signed QR, returns
  enriched JSON
- **Verifiable offline** — GSTN's e-Invoice QR Code Verifier app validates the signature with no
  live server call. Requires the signing certificate's public key
- If QR content is tampered with, signature verification fails and the e-invoice is invalid
- **GSTIN** = 15 chars: state code + PAN + entity number + `Z` + **check digit**; algorithm
  published on the GSTN portal
- Verification APIs exist (e.g. Vayana `Verify E-Invoice By Irn`) over fields `irn`, `irnDate`,
  `SellerGstin`, `buyerGstin`, `docType`, `docNo`, `docDate`, `totInvValue`, `itemCnt`,
  `mainHsnCode`
