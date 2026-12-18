# Funding-readiness evidence checklist

**Purpose:** organize verifiable project evidence before considering a funding application.  
**This is not application text and must not be copied as an application response.**

## Programme facts checked on 18 December 2026

The official [Emergent Ventures page](https://www.mercatus.org/emergent-ventures) states that applicants must be at least 13 years old, that only one application should be submitted per applicant and project, and that AI-written applications are not accepted except for proofreading. It also lists dedicated support for Africa and the Caribbean. The official application itself contains the instructions that govern submission.

Because the programme says it cannot add information omitted from a submitted application, complete a careful evidence check before submitting. Do not create multiple applications for the same applicant/project to test the system.

The programme's minimum age statement does not settle payment, contracting, tax, school, travel, or lab-access arrangements. For an applicant under 18, involve a parent or legal guardian in any such arrangements and confirm the programme's requirements through its official process. Do not publish personal identification, home address, private correspondence, or financial details in this repository.

**AI policy:** use this repository as a technical evidence index only. Write any application in your own words and follow the current official AI policy. Do not paste AI-generated proposal prose into the application.

## Evidence checklist

### 1. Define the project precisely
- [ ] State the specific technical problem being explored.
- [ ] Distinguish the project's contribution from prior SiN, TFLN, CROW, and linear-optical fusion research.
- [ ] Describe the project as exploratory simulation/layout work unless and until device measurements support a stronger description.
- [ ] Explain the architecture pivot and what was learned from the model result, including the assumptions behind it.

### 2. Demonstrate progress
- [x] Public source repository and documented architecture.
- [x] Automated Python 3.12 workflow for physics checks, geometry audit, and calibration software tests.
- [x] Calibration scripts and templates that label synthetic/template data.
- [x] Literature scalar benchmark audit for TFLN n₂.
- [ ] Real, permission-cleared calibration data.
- [ ] Independent technical review of at least one defined result.
- [ ] External reproduction by a researcher or student group.

### 3. Establish a credible next step
- [ ] Identify the exact model uncertainty the next stage will resolve.
- [ ] Obtain a domain expert's view on the proposed measurement or dataset.
- [ ] Define the deliverables and acceptance criteria before doing the work.
- [ ] Separate data-access, expert-review, software, and laboratory costs.
- [ ] Obtain current written quotes or documented access arrangements before stating a budget.
- [ ] Define what result would cause the project to change direction or stop.

### 4. Show why the work could matter beyond this repository
- [ ] Identify specific students, educators, or research groups who could use the open workflow.
- [ ] Ask at least one potential external user to try a reproducible analysis and give feedback.
- [ ] Record the actual barrier the workflow helps remove; do not assume it saves money or replaces a laboratory.
- [ ] Publish tutorials and well-documented calibration examples once source permissions allow.

### 5. Complete the submission check
- [ ] Read the current official application instructions in full immediately before submitting.
- [ ] Check that every scientific claim has an evidence source and that model outputs are not described as measurements.
- [ ] Check that no result, endorsement, partnership, user, or budget has been invented or overstated.
- [ ] Confirm any age-related contracting/payment requirements with a parent or legal guardian and the programme.
- [ ] Have a trusted adult review logistics and safeguarding, without replacing the applicant's own account of their work.
- [ ] Submit only after all required information is ready, following the programme's one-application rule.

## Where the evidence lives

| Question | Repository evidence |
|---|---|
| What is physically demonstrated versus simulated? | [Evidence Anchors](../EVIDENCE_ANCHORS.md) |
| What does the model predict? | [Prediction Sheet](../PREDICTION_SHEET.md) |
| What does the TFLN scalar benchmark say? | [TFLN benchmark audit](calibration/TFLN_N2_MODEL_INPUT_AUDIT.md) |
| How will real calibration data be assessed? | [Calibration plan](calibration/CALIBRATION_PLAN.md) and [calibration scripts](../experiments/calibration/README.md) |
| What should an independent reviewer check? | [Independent technical review checklist](INDEPENDENT_TECHNICAL_REVIEW_CHECKLIST.md) |
| What must happen before stronger claims or fabrication? | [Research roadmap](RESEARCH_ROADMAP.md) |

## Sources

- [Emergent Ventures — official programme page](https://www.mercatus.org/emergent-ventures), checked 18 December 2026.
- [Emergent Ventures Africa & the Caribbean — programme announcement](https://www.mercatus.org/announcements/mercatus-center-announces-launch-emergent-ventures-africa-caribbean), 27 June 2023.
