<!-- Proposal as submitted to the Applied AI Studies project board (Dec 2026). Kept unchanged for reference. -->

# An Agentic AI Virtual Try-On System for Fashion E-commerce

**AI 1010 project proposal — Honglin Chen**

**Status:** Revised proposal and repository setup only. The prototype, API integration, privacy controls, and experiments described below are planned deliverables; they have not yet been implemented or verified. No experimental results are claimed.

GitHub repository: https://github.com/NoahChengzfls/ai1010-virtual-try-on

This project will develop and evaluate an AI virtual try-on prototype for fashion e-commerce. A user will upload a photo of a person and an image of a garment, and the system will generate a preview of that person wearing the selected item. The central question is how reliably the system can preserve clothing details and the person's appearance while producing a visually plausible result.

The initial scope will focus on tops using clear, front-facing photos. The prototype will integrate an existing virtual try-on or image-generation model through a simple web interface. The main work will involve selecting a suitable model, connecting the inputs and outputs, handling failed requests, and developing a repeatable evaluation process.

Evaluation will compare a basic generation workflow with an improved version using the same test inputs. Potential improvements include clearer input guidance, image preprocessing, or revised generation instructions. One change will be tested at a time, with the model version and other generation settings held constant where supported. A scoring guide defined before testing will assess garment color, pattern and shape preservation, consistency of the person's appearance, and visible image artifacts. The project will also record completion rate, processing time, and generation cost. Successful and unsuccessful outputs will both be retained in the restricted evaluation dataset for the retention period below, so conclusions reflect the full set of results.

An optional extension will explore automated quality checks that flag problems such as altered garment details or distorted body features. These checks will be compared with human assessments to determine whether they provide useful feedback. If time and resources allow, the workflow may use that feedback to make a limited retry. This extension will be omitted if it would reduce time available for the core prototype and evaluation.

Estimated timeline and weekly time commitment:
I plan to devote approximately 14 hours during the submission week of December 8-11, 2026. This is a compressed, one-week implementation plan.
- December 8 (3 hours): finalize the specification, choose the model/provider, verify API access and data-handling terms, prepare permitted test images, and freeze the evaluation rubric.
- December 9 (4 hours): build the basic interface and generation workflow, handle failed requests, and record baseline results.
- December 10 (4 hours): implement one focused improvement, repeat the evaluation on the same inputs, and compare quality, completion rate, time, and cost.
- December 11 (3 hours): verify the prototype, document limitations and AI assistance, complete the report and demonstration, and submit by 11:59 p.m. Nashville time.
The schedule prioritizes a small, documented test set and one defensible comparison. If model access or reliability is inadequate, I will document the blocker and reduce scope rather than claim unperformed tests.

Photo storage, access, and deletion:
Testing will use my own images or images with documented permission or appropriate licenses. Permission must cover the intended processing; identifiable photos of other people will require explicit consent to external-model processing. Public availability alone will not be treated as permission. Image metadata such as location information will be removed before processing.

The prototype will run locally for the course demonstration. Uploaded photos will be processed in memory where possible; any temporary files will be removed when the request finishes or fails, with leftover temporary files cleared on startup. Evaluation images and outputs will be saved only in a separate access-restricted local folder on a password-protected device with disk encryption enabled and cloud synchronization disabled. Raw photos, identifiable outputs, consent records, and API keys will not be committed to GitHub. The repository will contain code, documentation, non-identifying result tables, and only examples explicitly cleared for public sharing.

An external model will be accessed through its official authenticated API using a developer-controlled account. API keys will remain in server-side environment variables, never in browser code or GitHub. Only the selected images and necessary generation instructions will be sent to the named provider; the prototype will not give the provider access to the rest of the photo folder. Before the first external upload, the model/provider, access requirements, usage cost, training-use settings, retention period, and available deletion controls will be documented in the README and disclosed in the interface. Model selection and API access are not yet confirmed. Until those checks are complete, external testing will use only appropriately licensed, non-identifying samples. If the provider's terms do not support the planned handling of identifiable photos, those photos will not be uploaded.

Users will be able to clear the current session's inputs and outputs. Separately retained evaluation photos and generated images will be deleted within 30 days after final submission, or earlier upon a participant's request, including project-controlled temporary copies and backups, if any. Non-identifying scores, settings, timing, cost, and failure notes may remain as evaluation evidence. Deletion from the local application does not guarantee deletion from a provider's systems; any provider-side copies will be subject to its verified retention policy and available deletion requests. These limits will be stated before upload.

Expected deliverables include a working prototype, a written specification, a documented test set, a comparison of the baseline and improved workflows, and a final report explaining what worked, what failed, and what should be improved next. GitHub issues, commits, and experiment records will document development decisions and the use of AI coding assistants. Any existing PerFit components and contributions from others will be clearly distinguished from new work completed for the course.

The prototype is intended to visualize appearance; its evaluation will not establish physical fit, sizing accuracy, or an effect on return rates.
