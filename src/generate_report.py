"""Assemble the project report in the supplied SST Word template."""

import argparse
import json
from datetime import datetime
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt


def add_paragraph(document, text="", style=None, bold_prefix=None):
    paragraph = document.add_paragraph(style=style)
    if bold_prefix and text.startswith(bold_prefix):
        paragraph.add_run(bold_prefix).bold = True
        paragraph.add_run(text[len(bold_prefix) :])
    else:
        paragraph.add_run(text)
    return paragraph


def add_table(document, headers, rows):
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Normal Table"
    for cell, value in zip(table.rows[0].cells, headers):
        cell.text = str(value)
        for run in cell.paragraphs[0].runs:
            run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = str(value)
    document.add_paragraph()
    return table


def add_heading(document, text, level=1):
    return document.add_heading(text, level=level)


def add_page_number(section):
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    run._r.addnext(field)


def add_toc(document):
    paragraph = document.add_paragraph()
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), 'TOC \\o "1-3" \\h \\z \\u')
    paragraph._p.append(field)
    add_paragraph(document, "Update the table of contents in Word before submission.")


def set_document_format(document):
    for style_name in ("Normal", "Heading 1", "Heading 2", "Heading 3"):
        style = document.styles[style_name]
        style.font.name = "Book Antiqua"
        style.font.size = Pt(12 if style_name == "Normal" else 12)
        if style_name == "Normal":
            style.paragraph_format.line_spacing = 1.5
    for section in document.sections:
        section.left_margin = Inches(1.18)
        section.right_margin = Inches(0.98)
        section.top_margin = Inches(0.98)
        section.bottom_margin = Inches(0.98)
        add_page_number(section)


def clear_document_body(document):
    body = document._element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)


def main():
    parser = argparse.ArgumentParser(description="Generate a thesis report using the SST .docx template.")
    parser.add_argument("--template", required=True, help="Path to the supplied SST Thesis Project Template .docx")
    parser.add_argument("--matches", default=None, help="Public-match CSV (defaults to the most recently fetched file)")
    parser.add_argument("--details", default="data/raw/details/match_features.csv")
    parser.add_argument("--dataset", default="data/processed/model_dataset.csv")
    parser.add_argument("--metrics", default="reports/model_metrics.json")
    parser.add_argument("--importance", default="reports/feature_importance.csv")
    parser.add_argument("--output", default="reports/DraftEdge_Thesis_Report.docx")
    parser.add_argument("--candidate-name", default="[Candidate Name]")
    parser.add_argument("--registration-number", default="[Registration Number]")
    parser.add_argument("--supervisor-name", default="[Supervisor Name]")
    args = parser.parse_args()

    template = Path(args.template)
    if args.matches:
        matches_path = Path(args.matches)
    else:
        candidates = list(Path("data/raw").glob("public_matches_*.csv"))
        if not candidates:
            raise FileNotFoundError("No data/raw/public_matches_*.csv file found.")
        matches_path = max(candidates, key=lambda path: path.stat().st_mtime)
    for input_path in (template, matches_path, Path(args.details), Path(args.dataset), Path(args.metrics), Path(args.importance)):
        if not input_path.is_file():
            raise FileNotFoundError(f"Required report input not found: {input_path}")

    match_list = pd.read_csv(matches_path)
    details = pd.read_csv(args.details)
    dataset = pd.read_csv(args.dataset)
    metrics = json.loads(Path(args.metrics).read_text(encoding="utf-8"))
    importance = pd.read_csv(args.importance).head(10)

    patch = metrics.get("patch")
    if patch is None:
        raise ValueError("Training metrics do not identify a single patch.")
    classes = dataset["target"].value_counts().to_dict()
    timeline_rows = 0
    if "gold_diff_10min" in dataset and "xp_diff_10min" in dataset:
        timeline_rows = int(dataset[["gold_diff_10min", "xp_diff_10min"]].notna().all(axis=1).sum())
    detail_patch_counts = details["patch"].value_counts(dropna=False).sort_index()
    training_rows = len(dataset)
    cv = metrics["selected_cv"]
    holdout = metrics["holdout"]
    baseline = metrics["logistic_regression_holdout"]
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    document = Document(str(template))
    clear_document_body(document)
    set_document_format(document)

    title = "PREDICTING MATCH OUTCOMES IN DOTA 2 USING MACHINE LEARNING: A DRAFT AND EARLY-GAME PERFORMANCE ANALYSIS"
    for text in (
        "SCHOOL OF SCIENCE AND TECHNOLOGY",
        "",
        title,
        "",
        args.candidate_name,
        f"Registration No.: {args.registration_number}",
        "",
        "A Thesis/Project Submitted in Partial Fulfilment of the Requirements for the Award of the Degree of Bachelor of Data Science of The Open University of Kenya",
        "",
        datetime.now().strftime("%B %Y").upper(),
    ):
        paragraph = add_paragraph(document, text)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.add_page_break()

    add_heading(document, "COPYRIGHT", 1)
    add_paragraph(document, "All rights reserved. No part of this thesis/project may be reproduced, stored in a retrieval system, or transmitted in any form or by any means without the prior written permission of the author or The Open University of Kenya.")
    add_paragraph(document, f"© {datetime.now().year}, {args.candidate_name}")
    document.add_page_break()

    add_heading(document, "DECLARATION", 1)
    add_paragraph(document, "I hereby declare that this thesis/project is my original work and has not been submitted for the award of a degree in any other university or institution of higher learning.")
    add_paragraph(document, f"Candidate: {args.candidate_name}")
    add_paragraph(document, "Signature: __________________________________    Date: ______________")
    add_paragraph(document, f"Supervisor: {args.supervisor_name}")
    add_paragraph(document, "Signature: __________________________________    Date: ______________")
    document.add_page_break()

    add_heading(document, "DEDICATION", 1)
    add_paragraph(document, "Not included; dedication is optional in the supplied template.")
    document.add_page_break()
    add_heading(document, "ACKNOWLEDGEMENTS", 1)
    add_paragraph(document, "[Candidate to complete and verify acknowledgements before submission. No personal contributions have been presumed.]")
    document.add_page_break()

    add_heading(document, "ABSTRACT", 1)
    abstract = (
        f"This project investigates whether a machine-learning model can provide an accessible estimate of Dota 2 match outcome from the hero draft. "
        f"The practical problem is that amateur players and analysts have limited access to reproducible, low-cost draft analytics, while match data vary with skill bracket, game mode, patch and data completeness. "
        f"The study therefore designed a reproducible pipeline using OpenDota public match and detail endpoints, restricted the target population to ranked Divine matches (average rank tier 70-79), filtered to complete balanced 5-versus-5 matches, and selected patch {patch} for analysis. "
        f"The final patch-specific dataset contained {training_rows:,} usable matches ({classes.get(1, 0):,} Radiant wins and {classes.get(0, 0):,} Dire wins). "
        f"Side-specific hero one-hot features were used to train a logistic-regression baseline and XGBoost classifiers. Both models were evaluated by stratified {metrics['cv_folds']}-fold cross-validation on the training partition; eight XGBoost configurations varying tree depth, estimator count and learning rate were compared, and a separate stratified holdout was reserved for final evaluation. "
        f"The selected XGBoost model achieved mean cross-validated accuracy {cv['cv_accuracy_mean']:.3f} (SD {cv['cv_accuracy_std']:.3f}) and ROC-AUC {cv['cv_roc_auc_mean']:.3f} (SD {cv['cv_roc_auc_std']:.3f}); holdout accuracy was {holdout['accuracy']:.3f} and ROC-AUC was {holdout['roc_auc']:.3f}. The logistic baseline's cross-validated ROC-AUC was {metrics['logistic_regression_cv']['roc_auc_mean']:.3f} (SD {metrics['logistic_regression_cv']['roc_auc_std']:.3f}) and its holdout ROC-AUC was {baseline['roc_auc']:.3f}. "
        f"These modest results are close to chance; the logistic baseline slightly exceeded XGBoost on holdout ROC-AUC, so practical utility or model superiority is not established. "
        f"A command-line interface loads the trained artifact and reports complementary Radiant and Dire probabilities from a user-entered draft. The output is a model estimate rather than a calibrated betting forecast. "
        f"Only {timeline_rows:,} rows had complete ten-minute gold and experience data, so those post-draft variables were not included in the draft-stage model. "
        f"The results demonstrate a reproducible prototype, not universal or causal prediction: performance is conditional on one patch and rank bracket, OpenDota coverage and the sampling process. Further work should test temporal and cross-patch generalisation, calibrate probabilities, and expand the empirical literature and independent data-quality review before operational use."
    )
    add_paragraph(document, abstract)
    add_paragraph(document, "Keywords: Dota 2, esports analytics, match outcome prediction, hero draft, XGBoost, cross-validation")
    document.add_page_break()

    add_heading(document, "TABLE OF CONTENTS", 1)
    add_toc(document)
    document.add_page_break()
    add_heading(document, "LIST OF TABLES", 1)
    add_paragraph(document, "Table 3.1: Research objectives, variables, analysis and tools")
    add_paragraph(document, "Table 4.1: Dataset composition")
    add_paragraph(document, "Table 4.2: Patch distribution")
    add_paragraph(document, "Table 4.3: Target-class distribution")
    add_paragraph(document, "Table 4.4: Cross-validation and holdout performance")
    add_paragraph(document, "Table 4.5: Top XGBoost feature importances")
    add_heading(document, "LIST OF FIGURES", 1)
    add_paragraph(document, "Figure 2.1: Conceptual framework")
    add_paragraph(document, "Figure 3.1: Data acquisition and model development pipeline")
    add_heading(document, "LIST OF ABBREVIATIONS AND ACRONYMS", 1)
    add_table(document, ["Abbreviation", "Meaning"], [
        ("API", "Application Programming Interface"),
        ("AUC", "Area Under the Receiver Operating Characteristic Curve"),
        ("CV", "Cross-validation"),
        ("MOBA", "Multiplayer Online Battle Arena"),
        ("ROC", "Receiver Operating Characteristic"),
        ("XGBoost", "Extreme Gradient Boosting"),
    ])
    add_heading(document, "LIST OF APPENDICES", 1)
    add_paragraph(document, "Appendix A: Reproduction commands and feature dictionary")
    add_paragraph(document, "Appendix B: Data-integrity and responsible-use notes")

    document.add_page_break()
    add_heading(document, "CHAPTER ONE: INTRODUCTION", 1)
    add_heading(document, "1.1 Background of the Study", 2)
    add_paragraph(document, "Dota 2 is a team-based multiplayer online battle arena in which two teams of five select heroes and compete to destroy the opposing Ancient. A match combines a pre-game draft with in-game decisions, team coordination and changing objectives. This creates a prediction problem with more than one meaningful time horizon: a draft-stage estimate can support pre-match discussion, while a later estimate can use gold, experience, kills and structures observed during play. Those questions must not be conflated because in-game variables are unavailable at draft time and can encode information close to the outcome.")
    add_paragraph(document, "Esports research has applied classification and regression to match records, replay states, player histories and communication data. Prior work illustrates how apparent predictive performance changes with the information available: hero selection and player-champion experience are pre-game signals, whereas replay state, tower status, chat and match duration are available only after play begins. A high score from a later time point is therefore not evidence that a draft-only model is equally accurate. Cross-game research in League of Legends also provides useful methodological comparisons, but different rules, populations, features and outcome timing limit direct transfer to Dota 2.")
    add_paragraph(document, "This project focuses on the availability of accessible, reproducible draft analytics for amateur players and analysts, including those in Kenya and the wider East African gaming community. The application is intended as a lightweight demonstration rather than a deployed commercial service. The study uses OpenDota public match records, narrows the data to a single Divine rank-tier range and one patch, and exposes the trained model through a command-line draft interface.")
    add_paragraph(document, "A single-patch scope is important because hero abilities, item interactions and game balance change over time. OpenDota reports match metadata and patch identifiers, but public API availability and parsing completeness are not guaranteed. The project consequently treats data validation as part of the method rather than assuming every returned match is a completed and usable training example.")

    add_heading(document, "1.2 Statement of the Problem", 2)
    add_paragraph(document, "Amateur teams and analysts generally lack the time and specialist infrastructure to build a repeatable, data-backed draft evaluation tool. Public match records offer a possible foundation, but a naïve dataset can combine patches, skill levels, game modes and incomplete matches. Such contamination can produce misleading hero features and evaluation scores. The initial local extract contained 468 detail rows, all tagged patch 61; 424 had only four Radiant heroes and no Dire heroes, while many records represented active matches with very short durations. These observations showed that merely increasing the row count would not address the core validity problem.")
    add_paragraph(document, "The specific problem addressed is whether a carefully filtered, single-patch sample of ranked Divine matches can support a reproducible draft-only win-probability prototype, and how reliably that prototype performs under cross-validation and a held-out test partition. Without explicit cohort rules, patch filtering and data-quality checks, analysts could overstate performance or apply predictions outside the population on which the model was evaluated. An accessible prototype should make its limited scope and uncertainty visible.")

    add_heading(document, "1.3 Purpose of the Study", 2)
    add_paragraph(document, "The purpose of this project is to develop and evaluate a reproducible Dota 2 match-outcome prediction pipeline and a lightweight command-line interface that estimates win probability from a complete hero draft for ranked Divine matches in one selected patch.")
    add_heading(document, "1.4 Research Objectives", 2)
    add_heading(document, "1.4.1 General Objective", 3)
    add_paragraph(document, "To develop and evaluate a patch-specific machine-learning prototype for predicting Dota 2 match outcomes from hero draft composition.")
    add_heading(document, "1.4.2 Specific Objectives", 3)
    for item in (
        "To collect and validate completed ranked Divine match records from OpenDota and construct a complete-draft dataset for one patch.",
        "To compare logistic regression with tuned XGBoost models using stratified cross-validation and a separate holdout set.",
        "To implement a command-line interface that accepts both teams' hero picks and reports model-estimated win probabilities.",
    ):
        add_paragraph(document, item, "List Paragraph")
    add_heading(document, "1.5 Research Questions", 2)
    for item in (
        "How many complete, ranked Divine matches are available in the selected patch after applying the stated data-quality criteria?",
        "How do a logistic-regression baseline and tuned XGBoost compare on draft-only prediction under cross-validation and held-out evaluation?",
        "Can the trained model provide a reproducible and usable probability estimate for a valid user-entered draft?",
    ):
        add_paragraph(document, item, "List Paragraph")
    add_heading(document, "1.6 Research Hypotheses", 2)
    add_paragraph(document, "Formal null-hypothesis testing was not undertaken. This is a predictive benchmarking project; the reported cross-validation and holdout metrics estimate classification performance and do not establish causal effects or statistical significance between models.")
    add_heading(document, "1.7 Significance of the Study", 2)
    add_paragraph(document, "The project provides a small, reproducible example of applying supervised learning to public esports data while making population filters and evaluation design explicit. Amateur analysts can inspect a draft estimate without commercial infrastructure, and students can reproduce the collection, feature engineering, model comparison and inference steps. Methodologically, the work distinguishes pre-game hero picks from post-draft game-state features and reserves a holdout set after selecting parameters within the training partition. The results can inform subsequent work on patch drift, calibration, hero synergy and temporal validation.")
    add_paragraph(document, "The practical benefit is limited to exploratory decision support. The model does not assess player-specific ability, team coordination, draft order, bans, role assignments or current-game events, and it should not be used to place bets or make consequential decisions.")
    add_heading(document, "1.8 Scope and Delimitations", 2)
    add_paragraph(document, f"The analytical population is completed, balanced, ranked Dota 2 matches with OpenDota average rank tier 70-79 (Divine), a complete set of five distinct heroes on each side, duration of at least ten minutes, and patch {patch}. The final modelling table contains {training_rows:,} records. The model uses side-specific hero indicators and predicts Radiant victory. The interface accepts numeric hero IDs and only scores heroes represented in its training schema. The work excludes live match feeds, player-specific profiles, bans, team identities, multiple patches and external professional tournament data.")
    add_heading(document, "1.9 Limitations of the Study", 2)
    add_paragraph(document, "The single patch and rank bracket constrain external validity. OpenDota's community-maintained API can have missing, delayed or inconsistently parsed match details; the initial extract exposed severe completeness problems. API sampling is availability-based, not a random sample of all Dota 2 games. The initial run requested 3,000 public match-list records, but detail retrieval and the selected patch determine the actual model sample. A fixed random split and shuffled stratified folds do not test future-patch or time-based generalisation. Predicted probabilities have not been calibrated, and hero IDs are accepted only if represented in the model's training features. The cyber-security assessment mentioned in project planning was not supplied; this report therefore records only the data-integrity risks evidenced in the project files and does not claim that a security audit was conducted.")
    add_heading(document, "1.10 Operational Definition of Key Terms", 2)
    add_table(document, ["Term", "Operational definition"], [
        ("Draft-only prediction", "Prediction using only which heroes are assigned to Radiant and Dire, before match play."),
        ("Divine rank tier", "OpenDota average rank-tier values from 70 through 79, as selected in the collection pipeline."),
        ("Patch", f"The OpenDota patch identifier attached to a match; the analysis includes patch {patch} only."),
        ("Radiant win", "Binary target: 1 when radiant_win is true and 0 otherwise."),
        ("Win probability", "The XGBoost classifier's uncalibrated predict_proba output for Radiant victory."),
    ])
    add_heading(document, "1.11 Organisation of the Study", 2)
    add_paragraph(document, "Chapter One presents the context, problem, purpose, objectives, scope and limitations. Chapter Two critiques related esports prediction studies and identifies the gap. Chapter Three describes the research design, OpenDota data pipeline, features, validation and ethical safeguards. Chapter Four presents the dataset and model results. Chapter Five summarises findings, conclusions, recommendations and contributions.")

    document.add_page_break()
    add_heading(document, "CHAPTER TWO: LITERATURE REVIEW", 1)
    add_heading(document, "2.1 Introduction", 2)
    add_paragraph(document, "This review compares research on Dota 2 and League of Legends match prediction, separating pre-game draft information from in-game state and communication data. It considers the model families and validation claims reported by each study, then identifies the specific contribution and limits of the current single-patch draft prototype.")
    add_heading(document, "2.2 Theoretical Framework", 2)
    add_paragraph(document, "The study is grounded in supervised statistical learning, in which a model estimates a mapping from observed inputs to labelled outcomes and is expected to generalise beyond the training examples (Vapnik, 1998). For this project, the input is a vector encoding the heroes assigned to each side, and the target is whether Radiant won. This framing supports comparison between a regularised linear classifier and a tree-ensemble classifier, while requiring that test observations remain separate from hyperparameter selection.")
    add_paragraph(document, "The framework also treats prediction as decision support rather than causal explanation. A hero indicator associated with higher feature importance is not, by itself, evidence that the hero causes a win; pick frequency, role, draft order, player skill, side advantage and patch balance can confound associations. The model's scope is therefore bounded to the observed cohort and should not be interpreted as a universal ranking of heroes.")
    add_heading(document, "2.3 Conceptual Framework", 2)
    add_paragraph(document, "The independent variables are hero-pick indicators for both teams. Patch and skill tier define the study population and are controlled by filtering rather than fitted as model features. The dependent variable is Radiant victory. Data-source quality and match selection influence which observations enter the model.")
    add_paragraph(document, "Figure 2.1. Conceptual framework")
    add_table(document, ["Population and data controls", "Predictor variables", "Analysis", "Outcome"], [
        ("OpenDota records; ranked Divine tier; balanced mode; one patch; complete drafts", "Radiant hero indicators + Dire hero indicators", "Logistic baseline; XGBoost grid; stratified CV + untouched holdout", "Radiant win (0/1); draft-only probability estimate"),
    ])
    add_heading(document, "2.4 Empirical Literature Review", 2)
    add_heading(document, "2.4.1 Pre-game selection and player-skill signals", 3)
    add_paragraph(document, "Do et al. (2021) studied ranked League of Legends outcomes using each player's experience with the selected champion. Their deep neural network reached 75.1% accuracy after champion selection but before gameplay. The result is particularly relevant to the timing of this project: it shows that a pre-game estimate can contain signal, while also emphasizing player-champion experience as a confounder absent from the present data. Its champion-experience representation and player-level features are richer than team-level hero one-hot indicators, so the accuracy should not be compared as if the tasks were identical.")
    add_paragraph(document, "Arık (2023) compared several machine-learning approaches for League of Legends and reported accuracies around 0.95-0.97 for LightGBM, logistic regression and SVM. These results suggest that MOBA match records can support useful classification, but the abstract-level report does not provide enough detail here to harmonize prediction time, cohort, split design or feature leakage with the current study. The high values therefore motivate careful validation rather than serve as a performance target.")
    add_heading(document, "2.4.2 In-game state and match progression", 3)
    add_paragraph(document, "Johansson and Wikström (2015), in a bachelor's thesis, mined Dota 2 replays and reported a Random Forest result of 88.83% at a five-minute game-state point. Their work uses replay parsing and partial game-state information, not draft-only features. It is useful as early Dota-specific evidence but is less directly comparable to a pre-game user interface, and its thesis status and reported setup warrant cautious interpretation.")
    add_paragraph(document, "Zhigarev (2019) developed a multifactor regression example around Virtus Pro, describing team statistics and external measures such as audience and financial indicators. This provides a contextual, team-centred view of esports prediction, but the single-team example and externally sourced factors limit generalisation to public ranked matches and individual draft compositions.")
    add_paragraph(document, "Wilathgamuwa (2024) examined League of Legends data from the first ten minutes and reported 74.4% accuracy using machine-learning models including probabilistic, SVM and recurrent approaches. This is closer to the project's planned early-game features, yet it predicts after play has begun and uses another game's systems. It reinforces the need to identify the prediction horizon explicitly.")
    add_paragraph(document, "Yangibaev, Mattiev, and Mokwena (2025) evaluated Extra Trees, Random Forest and HistGradientBoosting for Dota 2 using OpenDota and Steam data with match-duration, structure, gold, experience, hero and item features. The paper reports peak test accuracy of 98.6% on matches longer than 60 minutes and emphasizes duration segmentation. Such features may be powerful for live or retrospective prediction but are unavailable at draft time; the result is not comparable to this study's pre-game model and raises the general issue of time-of-prediction leakage when duration or late game state is included.")
    add_heading(document, "2.4.3 Communication and richer multimodal signals", 3)
    add_paragraph(document, "Bapela, Ranchod, and Ingram (2025) analysed chat logs from 50,000 ranked Dota 2 matches. Their models reported up to 81.4% accuracy from chat alone and 98.4% when game events were combined, with greater predictive reliability during the 15-30 minute phase. This demonstrates that communication and event streams can encode team dynamics, but those inputs create privacy, moderation and timing considerations and are outside a draft-only interface. The strong increase from chat to combined events also illustrates why metrics must be interpreted alongside feature availability.")
    add_heading(document, "2.5 Critique of Existing Literature", 2)
    add_paragraph(document, "The literature spans very different prediction moments and target populations. Draft- or champion-selection studies can inform pre-game decisions, whereas replay, chat, structures, duration and mid-game events answer a later question. Accuracy figures across these studies are not directly comparable because they differ in game, cohort, features, label balance, sample size and validation protocol. Several high scores rely on information that may be downstream of the outcome or unavailable in a real-time draft decision. Some cited Dota studies are narrow team case studies or undergraduate theses rather than large, temporally validated evaluations.")
    add_paragraph(document, "The current study addresses part of this gap by defining one patch and rank range, rejecting incomplete drafts, excluding post-match duration from the model, selecting parameters only within the training data, and retaining a holdout. It does not resolve player-skill confounding, provide temporal external validation, test probability calibration, or measure user benefit. Feature importance is associative and should not be presented as causal hero strength.")
    add_heading(document, "2.6 Research Gaps", 2)
    for item in (
        "A locally reproducible Dota 2 draft-stage prototype using only the features available when a draft is complete.",
        "An explicit single-patch, single-rank-tier cohort with match completeness checks rather than accepting every public API row.",
        "A comparison of a linear baseline and tuned tree ensemble using fold-level stability measures plus a separate holdout.",
        "A concise, accessible interface that exposes scope limitations alongside the probability estimate.",
    ):
        add_paragraph(document, item, "List Paragraph")
    add_heading(document, "2.7 Summary of Literature Review", 2)
    add_paragraph(document, "Previous research shows that MOBA outcomes can be predicted from player-champion experience, draft picks, replay state, in-game statistics and chat. However, the prediction horizon materially changes the available signal and practical use. The literature supports the feasibility of a draft model but does not establish a directly comparable expected accuracy for the current population. This project contributes a controlled, reproducible local baseline and an explicit caveat that draft-only performance cannot be inferred from high mid-game or post-game scores.")

    document.add_page_break()
    add_heading(document, "CHAPTER THREE: RESEARCH METHODOLOGY", 1)
    add_heading(document, "3.1 Introduction", 2)
    add_paragraph(document, "This chapter documents a quantitative secondary-data study. The procedure comprises public match collection, filtering for the target cohort, detail retrieval, single-patch feature engineering, model comparison, holdout evaluation and command-line inference.")
    add_paragraph(document, "Figure 3.1. Data acquisition and model development pipeline")
    add_table(document, ["Collect and filter", "Retrieve details", "Select patch and encode", "Validate and deploy"], [
        ("3,000 target; Divine ranked; completed balanced mode; complete drafts", "Outcome, patch, ten heroes; optional ten-minute timelines", f"Patch {patch}; side-specific hero indicators", "CV parameter selection; holdout metrics; CLI probability"),
    ])
    add_heading(document, "3.2 Research Philosophy", 2)
    add_paragraph(document, "A positivist, measurement-oriented stance is adopted: match records are treated as observable inputs and the binary match result as a measurable outcome. The project estimates predictive association and does not claim a causal effect of hero picks.")
    add_heading(document, "3.3 Research Design", 2)
    add_paragraph(document, "The design is retrospective, quantitative and computational. The unit of analysis is a completed public match. A stratified random holdout estimates final within-cohort performance; stratified k-fold cross-validation on the training partition estimates variability for the logistic-regression baseline and compares XGBoost configurations. No human participants were recruited.")
    add_heading(document, "3.4 Study Area", 2)
    add_paragraph(document, "The game and public API define the data setting rather than a physical study site. The intended users include amateur Dota 2 players and analysts, including in Kenya, but the match corpus is global and no geographic representativeness is claimed.")
    add_heading(document, "3.5 Target Population", 2)
    add_paragraph(document, "The target population is public ranked Dota 2 matches represented by OpenDota in Divine average rank tiers 70-79. The observed sample is restricted further to a single patch, duration of at least ten minutes, balanced game modes and complete distinct hero picks for both sides.")
    add_heading(document, "3.6 Sampling Design", 2)
    add_heading(document, "3.6.1 Sample Size", 3)
    add_paragraph(document, f"The public match-list acquisition target was 3,000 records. The final patch-filtered modelling sample is {training_rows:,}; the count is limited by API detail completeness and the selected patch. This is not a probability sample and no population-wide sample-size formula is asserted. The selected sample has {classes.get(1, 0):,} Radiant wins and {classes.get(0, 0):,} Dire wins.")
    add_heading(document, "3.6.2 Sampling Technique", 3)
    add_paragraph(document, "Availability-based sampling was performed by paging backward through OpenDota's publicMatches endpoint with rank-tier bounds. The collection helper retained only ranked lobby records with average rank tier inside the chosen range, balanced game modes, completed duration, and two complete five-hero teams. Match details were then retrieved by ID. API errors, unavailable details and later validation failures can lead to records being omitted.")
    add_heading(document, "3.7 Data Collection", 2)
    add_heading(document, "3.7.1 Data Collection Instruments", 3)
    add_paragraph(document, "The instruments were Python scripts using requests and pandas and OpenDota's publicMatches and match-detail endpoints (OpenDota, n.d.). The fields retained for modelling are match ID for provenance, patch ID, Radiant result, hero IDs by side, and optional ten-minute gold and experience differentials. Player account identifiers are not included in the modelling table.")
    add_heading(document, "3.7.2 Data Collection Procedure", 3)
    for item in (
        "Query publicMatches with Divine rank-tier bounds and paginate backward using match IDs.",
        "Retain only completed ranked matches in balanced modes with duration of at least 600 seconds and five distinct heroes on each side.",
        "Fetch match details, reject missing outcomes, patch metadata or incomplete teams, and extract the match patch.",
        "Record ten-minute gold and experience differentials only when all ten player timelines provide the required minute index; otherwise retain missing values.",
        f"Inspect the patch distribution, choose patch {patch}, and generate side-specific hero indicators for that patch.",
        "Split into stratified training and holdout partitions; evaluate the logistic baseline and tune candidate XGBoost parameters by stratified cross-validation on training data, then evaluate both on the holdout.",
    ):
        add_paragraph(document, item, "List Paragraph")
    add_heading(document, "3.8 Pilot Study", 2)
    add_paragraph(document, "The previously available 468-row extract served as a pipeline pilot. It revealed 424 incomplete drafts with no Dire heroes and mostly very short records associated with current event/live matches. This prompted the explicit ranked-lobby, balanced-mode, complete-draft and duration filters and the removal of zero fallbacks for missing timelines. Pilot metrics were not used as final study results.")
    add_heading(document, "3.9 Validity and Reliability", 2)
    add_heading(document, "3.9.1 Validity", 3)
    add_paragraph(document, "Construct validity is supported by using only heroes available at the draft prediction point and defining Radiant victory as the target. Patch and skill bracket are controlled by cohort selection. Data validity is strengthened by checking lobby type, game mode, rank range, duration, patch, team sizes and distinct hero IDs. Remaining threats include unobserved player skill, draft order, party composition, API parsing errors, selection bias and temporal drift.")
    add_heading(document, "3.9.2 Reliability", 3)
    add_paragraph(document, f"Reproducibility is supported by fixed random seed {metrics.get('seed', 42)}, deterministic feature naming, a recorded patch, a saved model artifact and machine-readable metrics. Stratified {metrics['cv_folds']}-fold means and standard deviations expose split-to-split variability. These checks do not replace an independent data source, repeated collection over time, cross-patch evaluation or probability calibration.")
    add_heading(document, "3.10 Data Analysis and Presentation", 2)
    add_table(document, ["Objective", "Variables", "Analysis method", "Tool/software"], [
        ("Validate and scope matches", "Patch, average rank, duration, lobby/game mode, hero IDs", "API filtering, completeness checks and descriptive counts", "Python, requests, pandas"),
        ("Compare prediction models", "Side-specific hero indicators; Radiant win", "Logistic baseline; XGBoost grid; stratified CV; holdout accuracy and ROC-AUC", "scikit-learn, XGBoost"),
        ("Demonstrate draft scoring", "Ten selected hero IDs", "Predict class probability using saved fitted model", "Python CLI, joblib"),
    ])
    add_paragraph(document, "The XGBoost search varied max_depth (3, 5), n_estimators (100, 200) and learning_rate (0.05, 0.1), yielding eight candidates. Mean ROC-AUC on training folds selected the configuration. Accuracy and ROC-AUC are reported with fold standard deviations; the holdout also reports a classification report (scikit-learn developers, n.d.). Feature importance is presented as model-relative split importance, not a causal effect.")
    add_heading(document, "3.11 Ethical Considerations", 2)
    add_paragraph(document, "The study uses public match data and does not model player account identifiers or publish personal profiles. Match IDs remain in the local data for reproducibility and provenance; raw datasets and model artifacts are excluded from Git. Public availability is not a substitute for checking OpenDota and Valve terms, institutional ethics requirements, Kenya's Data Protection Act 2019 applicability, or any required research permit. No ethics approval, permit or formal cyber-security assessment was supplied for this report, so none is claimed. Predictions are exploratory and should not be used for betting or individual evaluation.")
    add_paragraph(document, "The known security-adjacent concern is data integrity: the initial collection included incomplete and in-progress matches. The controls in this pipeline reduce that risk but are not a penetration test or a full security assessment.")

    document.add_page_break()
    add_heading(document, "CHAPTER FOUR: DATA ANALYSIS, RESULTS AND DISCUSSION", 1)
    add_heading(document, "4.1 Introduction", 2)
    add_paragraph(document, f"This chapter reports the single-patch data and draft-only model evaluation. The chosen patch is {patch}; the final modelling table has {training_rows:,} complete drafts.")
    add_heading(document, "4.2 Response Rate", 2)
    add_paragraph(document, "Response rate is not applicable because the study uses secondary match records rather than recruited respondents. API coverage is described by the retrieved and retained match counts.")
    add_heading(document, "4.3 Demographic Characteristics of Respondents", 2)
    add_paragraph(document, "Not applicable: there were no human respondents. The relevant unit-of-analysis profile is the match cohort and target-class distribution shown below.")
    add_table(document, ["Dataset stage", "Records"], [
        ("Public match-list records fetched", f"{len(match_list):,}"),
        ("Full match details retained", f"{len(details):,}"),
        (f"Details tagged patch {patch}", f"{int((details['patch'] == patch).sum()):,}"),
        ("Final modelling rows", f"{training_rows:,}"),
        ("Complete ten-minute gold and XP timelines", f"{timeline_rows:,}"),
    ])
    add_paragraph(document, "Table 4.1. Dataset composition")
    add_table(document, ["Patch ID", "Detail rows"], [
        (patch_id, f"{int(count):,}") for patch_id, count in detail_patch_counts.items()
    ])
    add_paragraph(document, "Table 4.2. Patch distribution before single-patch filtering")
    add_table(document, ["Outcome", "Count", "Share"], [
        ("Radiant win", f"{classes.get(1, 0):,}", f"{classes.get(1, 0) / training_rows:.1%}"),
        ("Dire win", f"{classes.get(0, 0):,}", f"{classes.get(0, 0) / training_rows:.1%}"),
    ])
    add_paragraph(document, "Table 4.3. Target-class distribution")
    add_heading(document, "4.4 Descriptive Statistics", 2)
    add_paragraph(document, f"The sample contains {training_rows:,} matches from patch {patch}, with {len([c for c in dataset.columns if c.startswith(('radiant_hero_', 'dire_hero_'))])} side-specific hero indicator features. The target distribution is shown in Table 4.3. The ten-minute gold and experience fields were complete for {timeline_rows:,} rows; because the primary interface is draft-stage and incomplete timelines were common, those post-draft measurements were not imputed as zero or included in the fitted draft model.")
    add_heading(document, "4.5 Diagnostic / Assumption Tests", 2)
    add_paragraph(document, "The target is binary and the split and folds were stratified to preserve class proportions. No normality or homoscedasticity tests are applicable to this classification task. Duplicate match IDs were excluded during public-list pagination. No calibration curve, temporal holdout, external validation or formal statistical significance test was performed.")
    add_heading(document, "4.6 Findings per Objective", 2)
    add_heading(document, "4.6.1 Findings for Objective 1", 3)
    add_paragraph(document, f"The acquisition script requested 3,000 eligible ranked Divine public matches. The detail file contains {len(details):,} usable detailed matches across {len(detail_patch_counts)} patch identifiers; patch {patch} contributed {int((details['patch'] == patch).sum()):,} details, of which {training_rows:,} complete drafts entered the model table. The other patch rows were excluded before modelling.")
    add_heading(document, "4.6.2 Findings for Objective 2", 3)
    add_paragraph(document, f"Across the eight XGBoost configurations, the selected parameters were max_depth={metrics['selected_parameters']['max_depth']}, n_estimators={metrics['selected_parameters']['n_estimators']}, and learning_rate={metrics['selected_parameters']['learning_rate']}. The selected configuration's {metrics['cv_folds']}-fold mean accuracy was {cv['cv_accuracy_mean']:.3f} (SD {cv['cv_accuracy_std']:.3f}) and mean ROC-AUC was {cv['cv_roc_auc_mean']:.3f} (SD {cv['cv_roc_auc_std']:.3f}). On the untouched holdout, accuracy was {holdout['accuracy']:.3f} and ROC-AUC was {holdout['roc_auc']:.3f}. The logistic-regression baseline had CV accuracy {metrics['logistic_regression_cv']['accuracy_mean']:.3f} (SD {metrics['logistic_regression_cv']['accuracy_std']:.3f}) and CV ROC-AUC {metrics['logistic_regression_cv']['roc_auc_mean']:.3f} (SD {metrics['logistic_regression_cv']['roc_auc_std']:.3f}); its holdout accuracy was {baseline['accuracy']:.3f} and ROC-AUC was {baseline['roc_auc']:.3f}.")
    add_table(document, ["Model/evaluation", "Accuracy", "ROC-AUC"], [
        ("Logistic regression cross-validation mean", f"{metrics['logistic_regression_cv']['accuracy_mean']:.3f} ± {metrics['logistic_regression_cv']['accuracy_std']:.3f}", f"{metrics['logistic_regression_cv']['roc_auc_mean']:.3f} ± {metrics['logistic_regression_cv']['roc_auc_std']:.3f}"),
        ("XGBoost cross-validation mean", f"{cv['cv_accuracy_mean']:.3f} ± {cv['cv_accuracy_std']:.3f}", f"{cv['cv_roc_auc_mean']:.3f} ± {cv['cv_roc_auc_std']:.3f}"),
        ("XGBoost holdout", f"{holdout['accuracy']:.3f}", f"{holdout['roc_auc']:.3f}"),
        ("Logistic regression holdout", f"{baseline['accuracy']:.3f}", f"{baseline['roc_auc']:.3f}"),
    ])
    add_paragraph(document, "Table 4.4. Cross-validation and holdout performance")
    add_table(document, ["Feature", "XGBoost importance"], [
        (row.feature, f"{row.importance:.4f}") for row in importance.itertuples(index=False)
    ])
    add_paragraph(document, "Table 4.5. Top ten fitted-model feature importances")
    add_paragraph(document, "The fold standard deviations describe variability across these shuffled folds, not uncertainty over future patches or all ranked Dota matches. Holdout results are a single split and should be read alongside the cross-validation estimates.")
    add_heading(document, "4.6.3 Findings for Objective 3", 3)
    add_paragraph(document, "The command-line interface loads the saved model, accepts five distinct numeric hero IDs for each side, rejects overlapping or unseen heroes, and prints complementary Radiant and Dire probabilities. This verifies the existence of an end-to-end inference path. The estimate is not calibrated and no user-satisfaction study was conducted.")
    add_heading(document, "4.7 Hypothesis Testing", 2)
    add_paragraph(document, "No formal hypotheses were specified or tested. The project compares predictive metrics; it does not claim statistically significant superiority of XGBoost over logistic regression.")
    add_heading(document, "4.8 Discussion of Findings", 2)
    add_paragraph(document, "The data result is as important as the model result. The pilot file's apparent 468 rows did not represent 468 complete finished ranked matches: most drafts were incomplete and records included short live/event games. Filtering by cohort and draft completeness is necessary before model evaluation. The final set is substantially smaller than the 3,000-record acquisition target because patch matching and detailed parsing determine eligibility. This makes the selected model a prototype conditioned on observed API coverage, not a broad population model.")
    add_paragraph(document, f"The XGBoost model's mean cross-validated ROC-AUC was {cv['cv_roc_auc_mean']:.3f} (SD {cv['cv_roc_auc_std']:.3f}), while its holdout ROC-AUC was {holdout['roc_auc']:.3f}; the logistic baseline reached {baseline['roc_auc']:.3f} on the same holdout. These values indicate modest discrimination close to chance, and the baseline's slightly higher holdout AUC means the tuned ensemble did not demonstrate a clear practical advantage. No significance test was performed, so the small score differences should not be treated as evidence of superiority. The feature-importance output identifies which binary hero indicators the fitted ensemble used most, but correlated hero picks, side assignment and sampling can affect those rankings. Importance should guide further analysis, not be interpreted as a counterfactual hero win-rate.")
    add_paragraph(document, "The task timing explains why published Dota scores can be much higher than a draft estimate. Replay and game-state studies, long-duration datasets and chat-plus-event models observe information accumulated after picks. The current CLI deliberately excludes gold and experience at minute ten, both because those variables are not available before play and because timeline coverage is incomplete. This is consistent with the distinction between pre-game and in-game prediction found across the literature. A separate, clearly labelled in-game model could be evaluated if adequate timeline data are obtained.")
    add_paragraph(document, "Patch and rank delimitations reduce two major sources of heterogeneity but narrow applicability. Game updates can change hero strength and the composition of available picks; changes in skill distributions can also alter draft patterns. A future study should use chronological validation across patches, compare rank tiers, calibrate probabilities and evaluate whether adding player-champion familiarity materially improves a draft-stage model without collecting unnecessary personal information.")

    document.add_page_break()
    add_heading(document, "CHAPTER FIVE: SUMMARY, CONCLUSIONS AND RECOMMENDATIONS", 1)
    add_heading(document, "5.1 Introduction", 2)
    add_paragraph(document, "This chapter summarises the work and conclusions within the patch-specific and rank-specific scope.")
    add_heading(document, "5.2 Summary of Findings", 2)
    add_heading(document, "5.2.1 Summary for Objective 1", 3)
    add_paragraph(document, f"The pipeline retrieved {len(match_list):,} public match-list rows for the rank-filtered acquisition request, retained {len(details):,} usable details, and constructed {training_rows:,} model rows for patch {patch}. It rejects incomplete drafts and ineligible modes, addressing clear integrity problems in the pilot extract.")
    add_heading(document, "5.2.2 Summary for Objective 2", 3)
    add_paragraph(document, f"Eight XGBoost configurations were evaluated with {metrics['cv_folds']}-fold stratified cross-validation; the selected model reached mean ROC-AUC {cv['cv_roc_auc_mean']:.3f} (SD {cv['cv_roc_auc_std']:.3f}) and holdout ROC-AUC {holdout['roc_auc']:.3f}. Holdout accuracy was {holdout['accuracy']:.3f}. Logistic-regression cross-validation mean ROC-AUC was {metrics['logistic_regression_cv']['roc_auc_mean']:.3f} (SD {metrics['logistic_regression_cv']['roc_auc_std']:.3f}); its holdout accuracy was {baseline['accuracy']:.3f} and ROC-AUC {baseline['roc_auc']:.3f}.")
    add_heading(document, "5.2.3 Summary for Objective 3", 3)
    add_paragraph(document, "A command-line tool accepts two five-hero drafts and outputs complementary model-estimated probabilities. It checks draft validity and prevents scoring hero IDs that the model did not encounter during training.")
    add_heading(document, "5.3 Conclusions", 2)
    add_paragraph(document, f"The project met its technical objective of producing a reproducible single-patch draft dataset, evaluating a draft-only model with cross-validation and a held-out partition, and implementing a command-line inference path. Within the selected Divine cohort and patch {patch}, XGBoost achieved cross-validated ROC-AUC {cv['cv_roc_auc_mean']:.3f} and holdout ROC-AUC {holdout['roc_auc']:.3f}; the logistic baseline's holdout ROC-AUC was {baseline['roc_auc']:.3f}. These scores indicate only modest discrimination close to chance and do not establish practical benefit or superiority. The evidence does not establish generalisation to other patches, ranks, game modes or professional tournaments.")
    add_paragraph(document, "Strict completeness checks were necessary: raw API rows cannot be assumed to be finished, ranked, balanced matches with ten picks. The model's probabilities should be understood as relative classifier outputs, not calibrated likelihoods or causal effects. The main contribution is a bounded and reproducible prototype together with explicit collection, validation and interpretation caveats.")
    add_heading(document, "5.4 Recommendations", 2)
    add_heading(document, "5.4.1 Recommendations for Practice / Policy", 3)
    for item in (
        "Use the tool only as exploratory draft discussion support, not as betting advice or a substitute for team judgement.",
        "Retain patch and rank-tier filters in any reported analysis and publish sample counts and validation protocol with metrics.",
        "Review OpenDota and Valve data terms and institutional research-ethics requirements before distributing any dataset or deploying the interface.",
        "Complete an independent cyber-security/data-integrity assessment if the project proceeds to a hosted service; this report does not claim such an assessment was performed.",
    ):
        add_paragraph(document, item, "List Paragraph")
    add_heading(document, "5.4.2 Recommendations for Further Research", 3)
    for item in (
        "Collect a larger sample and use chronological or leave-one-patch-out validation to measure patch drift.",
        "Obtain complete ten-minute timelines and evaluate a separate in-game model without conflating it with draft-stage prediction.",
        "Test probability calibration and report Brier score and calibration plots before presenting outputs as probabilities.",
        "Study player-champion experience or draft order only with a clear privacy rationale and appropriate ethical review.",
        "Compare feature importance with permutation importance or ablation studies and report uncertainty rather than causal hero claims.",
        "Conduct usability testing with intended amateur analysts before claiming stakeholder impact.",
    ):
        add_paragraph(document, item, "List Paragraph")
    add_heading(document, "5.5 Contribution to Knowledge", 2)
    add_paragraph(document, "The project contributes an accessible, reproducible pipeline for a narrowly defined Dota 2 population and makes the draft-stage boundary explicit. It documents practical data-integrity checks, compares a linear baseline with tuned boosted trees under cross-validation and holdout evaluation, and packages an inference interface. Its contribution is a methodological prototype rather than a novel learning algorithm or a general claim about the strongest heroes.")

    document.add_page_break()
    add_heading(document, "REFERENCES", 1)
    references = [
        "Arık, K. (2023). Machine learning models on MOBA gaming: League of Legends winner prediction. Acta Infologica, 7(1), 139-151. https://doi.org/10.26650/acin.1180583",
        "Bapela, T., Ranchod, P., & Ingram, B. (2025). Real-time prediction of Dota 2 match outcomes using in-game chat logs. Proceedings of the AAAI Conference on Artificial Intelligence and Interactive Digital Entertainment, 21(1), 186-195. https://doi.org/10.1609/aiide.v21i1.36822",
        "Do, T. D., Wang, S. I., Yu, D. S., McMillian, M. G., & McMahan, R. P. (2021). Using machine learning to predict game outcomes based on player-champion experience in League of Legends. Proceedings of the 16th International Conference on the Foundations of Digital Games, 1-5. https://doi.org/10.1145/3472538.3472579",
        "Johansson, F., & Wikström, J. (2015). Result prediction by mining replays in Dota 2 [Bachelor's thesis, Blekinge Institute of Technology]. DiVA. http://urn.kb.se/resolve?urn=urn:nbn:se:bth-2288",
        "OpenDota. (n.d.). OpenDota API documentation. Retrieved December 11, 2026, from https://docs.opendota.com/",
        "scikit-learn developers. (n.d.). Cross-validation: Evaluating estimator performance. scikit-learn. Retrieved December 11, 2026, from https://scikit-learn.org/stable/modules/cross_validation.html",
        "Vapnik, V. N. (1998). Statistical learning theory. Wiley.",
        "Wilathgamuwa, M. (2024). Kills or turrets: An exploratory data analysis and win prediction of League of Legends based on early-game data. 2024 9th International Conference on Information Technology Research, 1-6. https://doi.org/10.1109/icitr64794.2024.10857792",
        "Yangibaev, S., Mattiev, J., & Mokwena, S. (2025). DotA 2 match outcome prediction system using decision tree ensemble algorithms. Big Data and Cognitive Computing, 9(12), Article 302. https://doi.org/10.3390/bdcc9120302",
        "Zhigarev, I. (2019). Analysis and prediction of the cybersports match outcome in DOTA 2 discipline based on multi-factor regression on the example of the team Virtus Pro. Bulletin of Science and Practice, 5(10), 19-24. https://doi.org/10.33619/2414-2948/47/02",
    ]
    for reference in references:
        paragraph = add_paragraph(document, reference)
        paragraph.paragraph_format.left_indent = Inches(0.5)
        paragraph.paragraph_format.first_line_indent = Inches(-0.5)
    add_paragraph(document, "This report cites seven empirical esports prediction studies, one foundational learning-theory source and two data/method documentation sources, within the project brief's 5-8 empirical-source range. The supplied template recommends 50-100 references; confirm the binding requirement with the supervisor and expand the bibliography if that institutional minimum applies.")

    document.add_page_break()
    add_heading(document, "APPENDICES", 1)
    add_heading(document, "Appendix A: Reproduction commands and feature dictionary", 2)
    add_paragraph(document, "1. python src/fetch_data.py --matches 3000 --min-rank 70 --max-rank 79 --out data/raw")
    add_paragraph(document, "2. python src/fetch_match_details.py --input <public_matches.csv> --limit 3000 --min-rank 70 --max-rank 79")
    add_paragraph(document, f"3. python src/feature_engineering.py --input data/raw/details/match_features.csv --patch {patch}")
    add_paragraph(document, "4. python src/train_model.py --input data/processed/model_dataset.csv --cv-folds 5")
    add_paragraph(document, "5. python src/predict_draft.py --radiant 1,2,3,4,5 --dire 6,7,8,9,10")
    add_table(document, ["Field", "Meaning"], [
        ("radiant_hero_<id>", "1 if the hero appears on Radiant, otherwise 0."),
        ("dire_hero_<id>", "1 if the hero appears on Dire, otherwise 0."),
        ("gold_diff_10min", "Radiant minus Dire team gold at ten minutes; optional and excluded from draft inference."),
        ("xp_diff_10min", "Radiant minus Dire team experience at ten minutes; optional and excluded from draft inference."),
        ("target", "1 for a Radiant win and 0 for a Dire win."),
        ("match_id / patch", "Match provenance and patch filter; excluded from model features."),
    ])
    add_heading(document, "Appendix B: Data-integrity and responsible-use notes", 2)
    add_paragraph(document, "Initial data review found incomplete team composition and short/in-progress matches. The updated collectors filter to a completed ranked Divine cohort and complete drafts. Missing timeline fields remain missing and are not changed to zero. Raw files and serialized models are excluded from Git. No private player profile fields are used as model inputs. The project did not include a separate cyber-security assessment or ethics approval record; those must be supplied or confirmed by the institution if required.")

    settings = document.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings.append(update_fields)
    document.save(str(output))
    print(f"Generated report: {output}")
    print(f"Patch {patch}; {training_rows} model rows; {metrics['cv_folds']}-fold CV ROC-AUC {cv['cv_roc_auc_mean']:.3f}.")


if __name__ == "__main__":
    main()
