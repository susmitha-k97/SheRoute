# SheRoute Safety and Routing Design

## 1. Purpose

This document defines the initial approach used by SheRoute to
calculate road-level safety/risk scores and generate safety-aware
route recommendations.

The design prioritizes explainability and practical implementation.

---

## 2. Safety Intelligence Approach

SheRoute will initially use an explainable scoring-based approach.

The scoring system will combine validated safety-related features
available for the pilot area.

The initial approach is intentionally designed as a baseline before
introducing machine-learning models.

---

## 3. Candidate Safety Features

Potential features include:

- Accident frequency
- Accident severity
- Proximity to accident-prone locations
- Proximity to emergency facilities
- Lighting-related indicators where reliable data is available
- Community safety reports
- Other validated urban safety indicators

Only features supported by reliable data will be included in the
implemented scoring model.

---

## 4. Feature Normalization

Different safety features may have different numerical scales.

Therefore, features will be normalized before combining them.

For example:

Normalized Feature =
    (Feature Value - Minimum Value) /
    (Maximum Value - Minimum Value)

The exact normalization method may be adjusted based on the
characteristics of the available dataset.

---

## 5. Initial Risk Score

The initial road risk score will be calculated using a weighted
combination of normalized safety-related features.

Conceptually:

Risk Score =
    w1 × Accident Risk
  + w2 × Severity Risk
  + w3 × Infrastructure Risk
  + w4 × Community Report Risk

where:

- w1, w2, w3, w4 are feature weights
- the weights will be documented
- the weights may be adjusted during validation

The exact formula will be finalized after examining the available
data.

---

## 6. Safety Score

For user-facing interpretation, a safety score may be derived from
the estimated risk.

Conceptually:

Safety Score = 1 - Risk Score

after appropriate normalization to the selected score range.

The system will clearly communicate that the score represents an
estimated relative safety level based on available data.

---

## 7. Explainability

For every recommended route, the system should be able to identify
important factors influencing its score.

Example explanation:

"Route selected because it has lower estimated accident risk and
better proximity to emergency facilities."

The explanation will be based on the actual features used by the
scoring system.

---

## 8. Machine Learning Extension

Machine learning will not be assumed to be automatically superior
to the baseline scoring method.

If sufficient labeled historical data becomes available, suitable
machine-learning models may be evaluated.

Possible models include:

- Logistic Regression
- Random Forest
- Gradient Boosting

The ML model may estimate the probability or relative likelihood
of a safety-related risk condition.

The ML approach will be compared against the explainable baseline
using appropriate evaluation metrics.

---

## 9. Routing Objectives

SheRoute will provide three routing modes.

### 9.1 Fastest Route

The routing engine minimizes estimated travel time.

Objective:

Minimize Travel Time

---

### 9.2 Safest Route

The routing engine prioritizes routes with lower estimated risk.

Objective:

Minimize Safety Risk

---

### 9.3 Balanced Route

The routing engine considers both travel time and estimated risk.

Conceptually:

Route Cost =
    α × Normalized Travel Time
  + β × Normalized Risk

where:

- α represents the importance of travel time
- β represents the importance of safety risk
- α + β = 1

The values of α and β will be selected and documented during
implementation and validation.

---

## 10. Route Comparison

For a given source and destination, the system will compare
available route alternatives.

The interface may display:

| Route | Travel Time | Risk Level | Mode |
|---|---:|---:|---|
| Route A | Lower | Higher | Fastest |
| Route B | Higher | Lower | Safest |
| Route C | Moderate | Moderate | Balanced |

The actual values will be generated from the implemented routing
and safety models.

---

## 11. Road-Level Risk Propagation

Each road segment will have an associated risk value.

When evaluating a route, the routing engine will aggregate the
risk values of the road segments forming that route.

The aggregation method will be defined during implementation and
validated using the available data.

---

## 12. Important Limitation

SheRoute does not guarantee that a route is completely safe.

The system provides decision support based on available,
processed, and validated data.

A low risk score does not imply zero risk.

---

## 13. Design Philosophy

The safety engine follows the principle:

Transparent Baseline
        ↓
Data Validation
        ↓
Feature Engineering
        ↓
Risk Scoring
        ↓
ML Evaluation (if data supports it)
        ↓
Route Optimization

Machine learning is therefore treated as an enhancement to the
system rather than something added without sufficient data.