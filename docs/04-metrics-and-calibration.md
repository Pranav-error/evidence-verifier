# 04 — Metrics and calibration

## The scorer: a glass box, not a black box with SHAP attached

The fraud-XAI literature is uniformly **XGBoost / LightGBM / CatBoost with post-hoc SHAP**
(e.g. arXiv:2505.10050, "Financial Fraud Detection Using Explainable AI and Stacking Ensemble
Methods"; and the April 2025 GBM+XAI review). Explainable Boosting Machines appear in insurance
claims work (arXiv:2503.21321, "Explainable Boosting Machine for Predicting Claim Severity and
Frequency in Car Insurance").

**No published work applies an intrinsically interpretable GAM over *forensic* features for
document fraud.** That is genuine white space, and it is defensible:

> Post-hoc SHAP explains a black box's guess. An EBM term over "GSTIN checksum failed" is a fact.

Every contribution is a claim a human can independently check in ten seconds.

### The verdict, as shipped

```
shipping_proof_TXN8841.pdf                                    0.87

  GSTIN check digit failed                                   +0.41
  3 incremental updates, /Producer changed between them      +0.28
  Line items sum ₹4,720; stated total ₹6,200                 +0.18

  Above the α = 0.02 conformal threshold — routed to human
  review, not auto-rejected.
  Guaranteed false-positive rate at this setting: ≤ 2%.
```

Nobody else in that room will bring a glass-box GAM to a risk track. Almost everyone will
bring gradient boosting with a SHAP plot attached.

Implementation: `interpret` (InterpretML) `ExplainableBoostingClassifier`.

---

## The calibration finding — the part that actually wins

`DocForge-Bench` (arXiv:2603.01433v2, Zhao, Xia, Wei, Zhang, Mo, Zhang, Dai, Chen, Tao, Ren;
Mar 2026) ran **14 methods across 8 datasets**, zero-shot, with published pretrained weights
and no domain adaptation — reflecting the realistic deployment scenario where practitioners
lack labelled document training data.

**Methods (14):** general — TruFor, ManTraNet, MVSS-Net, CAT-Net, PSCC-Net, IML-ViT, SAFIRE;
document-specific — DocTamper, DTD, FFDN, CAFTB-Net, TIFDM, ASCFormer, ADCD-Net.

**Datasets (8):** DocTamper, T-SROIE, RealTextManipulation, Tampered-IC13, ReceiptForgery,
MixTamper, FSTS-1.5k, FantasyID.

Its headline is not what anyone expects:

| Measurement | Value |
|---|---|
| Pixel-AUC across methods and datasets | **0.76 – 0.99** |
| Pixel-F1 at fixed threshold τ = 0.5 | **< 0.05** |
| Oracle-F1 (per-image optimal threshold) vs fixed-threshold F1 | **2–10×** |
| Tampered pixels per document | 0.27 – 4.17% |
| Tampered pixels, natural-image benchmarks | 10 – 30% |
| Oracle gap recovered by tuning one threshold on N = 10 in-domain images | **39 – 55%** |
| Methods achieving Pixel-F1 ≥ 0.3 on ≥ 6 datasets | **none** |
| Best mean F1 across datasets | 0.34 (CAFTB-Net and TruFor tied) |

### What it means

**The bottleneck is calibration, not discrimination.** The models *can* separate forged from
clean — the threshold is wrong, because document tampering touches a fraction of the pixels
that natural-image benchmarks do. The authors call it *"score-distribution shift, not feature
collapse."*

Notably, CAFTB-Net and TruFor tie — **contradicting the assumption that document-specific
training guarantees superiority.**

Their verdict, verbatim:

> *"No evaluated method works reliably out-of-the-box on diverse document types — document
> forgery detection remains an unsolved problem."*

---

## Conformal risk control — the answer to the FP-cost bar

Track 02's bar asks for *honest metrics including false-positive cost*. **Do not pick a
threshold and report the FP rate it happens to produce.**

Use **conformal risk control** to *set* the threshold so the false-positive rate is bounded at
a level you choose, with a **distribution-free finite-sample guarantee**, and abstain to human
review on the rest.

Key references:

- `Conformal Risk Control` — arXiv:2208.02814 (updated 13 Jun 2025). Extends conformal
  prediction to control the expected value of any **monotone loss function**.
- `Conformal Selective Prediction with General Risk Control` — arXiv:2603.24704. Selective
  Conformal Risk Control (SCRC): two-stage — first filter uncertain inputs, then construct
  conformal sets for accepted inputs.
- **Conformal Abstention** — formalises abstention as controlling risk below a user-specified
  tolerance while minimising the abstention rate.
- `A Joint Finite-Sample Certificate for Adaptive Selective Conformal Risk Control` —
  arXiv:2606.08517.

### The claim this lets you make

You do not say *"we got 94% precision."*

You say: **"Choose your tolerance for wrongly accusing a real customer. We guarantee it, and
here is the resulting abstention rate."**

That is a categorically better answer to the false-positive-cost bar than anyone else will
give, and it comes straight out of the field's own newest benchmark telling you where the real
problem is.

---

## The three numbers to report

### 1. Precision / recall on held-out data
Table stakes. Necessary, not sufficient, and not the headline.

### 2. Held-out forgery type — the generalisation test
Train on tampering types A, B, C. **Test on held-out type D.**

Cross-dataset literature shows detectors routinely collapse **100% → 47%** and **99% → 50%**
off-distribution. Root causes documented:

- **Method-specific learning** — detectors overfit to textural errors specific to the
  generation method used in training
- **Generator differences** — different generators have inherent structural differences;
  single-generator training does not transfer
- **Domain gaps** between training and test sets

This is the `verify_leakage_control.py` instinct, formalised. Precedent from that work: the
naive cosine-similarity leakage test was *useless* on lensing images (every pair scored above
0.986 because every image has a bright central arc); the discriminating control was comparing
validation-vs-train nearest-neighbour similarity against train-vs-train (0.99618 vs 0.99670).
**Design the control that can actually discriminate, not the obvious one.**

### 3. False-positive cost in rupees, with teeth
A chargeback responder's FP costs a representment fee. **Yours wrongly accuses a real customer
of forging a real receipt** — a denied legitimate refund, a customer-harm and regulatory
problem in Indian BFSI.

Ship the threshold sweep and the explicit human-review band.

### And the headline number
**How many corpus forgeries survive all six encoding checks?** If the answer is zero, that
beats any F1 — because it is a coverage claim about the adversary's move set, not a score on
a dataset.
