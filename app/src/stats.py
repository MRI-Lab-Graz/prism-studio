"""
Dataset statistics and consistency checking
"""

import re


def _extract_suffix_label(filename):
    """Return the terminal BIDS suffix token from a filename, or None."""
    name = str(filename or "").strip()
    if not name:
        return None

    lower_name = name.lower()
    for compound_ext in (".nii.gz", ".tsv.gz"):
        if lower_name.endswith(compound_ext):
            name = name[: -len(compound_ext)]
            break
    else:
        if "." in name:
            name = name.rsplit(".", 1)[0]

    if not name:
        return None

    suffix = name.rsplit("_", 1)[-1]
    if not suffix or "-" in suffix:
        return None
    return suffix


class DatasetStats:
    """Collect and analyze dataset statistics"""

    def __init__(self):
        self.subjects = set()
        self.sessions = set()
        self.modalities = {}  # modality -> file count
        self.acq_labels = {}  # modality -> set of acq- and MRI suffix differentiators
        self.tasks = set()
        self.beh_tasks = set()
        self.func_tasks = set()
        self.eeg_tasks = set()
        self.surveys = set()
        self.survey_variants = {}  # survey task -> set of acq- values
        self.biometrics = set()
        self.physio = set()
        self.environment = set()
        self.descriptions = {}  # type -> name -> description
        # On-disk inventory for procedure validation, collected during the one
        # dataset walk so procedure checks don't have to traverse it again.
        self.disk_sessions = set()  # ses-* folder names seen under any sub-*
        self.procedure_tasks = set()  # (session_id, task) pairs seen on disk
        self.total_files = 0
        self.sidecar_files = 0
        # For consistency checking
        self.subject_data = (
            {}
        )  # subject_id -> {sessions: {}, modalities: set(), tasks: set()}

    def add_procedure_tasks(self, session_id, filenames):
        """Record (session, task) pairs for procedure validation.

        Deliberately uses the procedure validator's own task pattern
        (``[^_]+``, hyphens included) rather than the stricter one behind
        ``tasks`` -- ``task-wellbeing-multi`` is one task here and
        ``wellbeing`` there, and PRISM703/704 are phrased against the former.
        """
        if not session_id:
            return
        for filename in filenames:
            if "_task-" not in filename:
                continue
            match = re.search(r"_task-([^_]+)", filename)
            if match:
                self.procedure_tasks.add((session_id, match.group(1)))

    def register_file(self, filename):
        """Register a generic file (non-subject specific)"""
        self.total_files += 1
        if filename.endswith(".json"):
            self.sidecar_files += 1

    def add_file(self, subject_id, session_id, modality, task, filename):
        """Add a file to the statistics"""
        if subject_id:
            self.subjects.add(subject_id)
        if session_id:
            self.sessions.add(f"{subject_id}/{session_id}")
        if modality:
            if modality not in self.modalities:
                self.modalities[modality] = 0
            self.modalities[modality] += 1
            # Track modality differentiators as independent labels so filters can
            # target either MRI suffixes (e.g. dwi, sbref) or acq values.
            acq_value = None
            if filename:
                acq_match = re.search(r"_acq-([A-Za-z0-9]+)", filename)
                if acq_match:
                    acq_value = acq_match.group(1)

            suffix_label = None
            if modality in ["anat", "dwi", "fmap", "perf"]:
                suffix_label = _extract_suffix_label(filename)

            if suffix_label:
                self.acq_labels.setdefault(modality, set()).add(suffix_label)
            if acq_value:
                self.acq_labels.setdefault(modality, set()).add(acq_value)

        # Only add to tasks if it's not a modality that has its own specific category
        if task and modality not in [
            "survey",
            "biometrics",
            "physio",
            "environment",
            "beh",
            "func",
            "eeg",
        ]:
            self.tasks.add(task)

        if modality == "beh" and task:
            self.beh_tasks.add(task)

        if modality == "func" and task:
            self.func_tasks.add(task)

        if modality == "eeg" and task:
            self.eeg_tasks.add(task)

        if modality == "survey":
            if task:
                self.surveys.add(task)
                acq_match = (
                    re.search(r"_acq-([A-Za-z0-9]+)(?:_|$)", filename)
                    if filename
                    else None
                )
                if acq_match:
                    self.survey_variants.setdefault(task, set()).add(
                        acq_match.group(1)
                    )
            match = re.search(r"_survey-([a-zA-Z0-9]+)", filename)
            if match:
                self.surveys.add(match.group(1))

        elif modality in ["physio"]:
            if task:
                self.physio.add(task)
            else:
                # Fallback task extraction
                match = re.search(r"_task-([^_.]+)", filename)
                if match:
                    self.physio.add(match.group(1))

        elif modality == "biometrics":
            if task:
                self.biometrics.add(task)
            match = re.search(r"_biometrics-([a-zA-Z0-9]+)", filename)
            if match:
                self.biometrics.add(match.group(1))

        elif modality == "environment":
            match = re.search(r"_recording-([a-zA-Z0-9]+)", filename)
            if match:
                self.environment.add(match.group(1))

        self.total_files += 1

        # Check for sidecar
        if filename.endswith(".json"):
            self.sidecar_files += 1

        # Track per-subject data for consistency checking
        if subject_id not in self.subject_data:
            self.subject_data[subject_id] = {
                "sessions": set(),
                "modalities": set(),
                "tasks": set(),
                "task_modalities": {},  # task -> modalities it was seen in
                "session_data": {},  # session_id -> {modalities: set(), tasks: set()}
            }

        subject_info = self.subject_data[subject_id]
        subject_info["modalities"].add(modality)
        if task:
            subject_info["tasks"].add(task)
            subject_info["task_modalities"].setdefault(task, set()).add(modality)

        if session_id:
            subject_info["sessions"].add(session_id)
            if session_id not in subject_info["session_data"]:
                subject_info["session_data"][session_id] = {
                    "modalities": set(),
                    "tasks": set(),
                }
            subject_info["session_data"][session_id]["modalities"].add(modality)
            if task:
                subject_info["session_data"][session_id]["tasks"].add(task)

    def add_description(self, entity_type, name, description):
        """Store description (OriginalName) for an entity"""
        if not description:
            return
        if entity_type not in self.descriptions:
            self.descriptions[entity_type] = {}
        # Only set if not already set (or overwrite? let's overwrite to be safe)
        self.descriptions[entity_type][name] = description

    def get_description(self, entity_type, name):
        """Get stored description"""
        return self.descriptions.get(entity_type, {}).get(name)

    def check_consistency(self, dropouts=None):
        """Check for consistency across subjects and return warnings.

        `dropouts` (src.dropouts.Dropouts): data declared as missing is not reported.
        """
        warnings = []

        if len(self.subjects) < 2:
            return warnings  # Can't check consistency with less than 2 subjects

        # Separate subjects with and without sessions
        subjects_with_sessions = {}
        subjects_without_sessions = {}

        for subject_id, data in self.subject_data.items():
            if data["sessions"]:
                subjects_with_sessions[subject_id] = data
            else:
                subjects_without_sessions[subject_id] = data

        # Check consistency within session-based subjects
        if len(subjects_with_sessions) > 1:
            warnings.extend(self._check_session_consistency(subjects_with_sessions, dropouts))

        # Check consistency within non-session subjects
        if len(subjects_without_sessions) > 1:
            warnings.extend(
                self._check_non_session_consistency(subjects_without_sessions, dropouts)
            )

        # Warn if mixing session and non-session structures
        if subjects_with_sessions and subjects_without_sessions:
            warnings.append(
                (
                    "WARNING",
                    "Mixed session structure",
                    f"{len(subjects_with_sessions)} subjects have sessions, {len(subjects_without_sessions)} don't",
                )
            )

        return warnings

    def _check_session_consistency(self, subjects_with_sessions, dropouts=None):
        """Check consistency among subjects with sessions"""
        warnings = []

        # Find all unique sessions across subjects
        all_sessions = set()
        for data in subjects_with_sessions.values():
            all_sessions.update(data["sessions"])

        # Summarize session prevalence to avoid huge "missing for subjects" lists
        present_by_session = {s: 0 for s in all_sessions}
        for _subject_id, data in subjects_with_sessions.items():
            for ses in data["sessions"]:
                if ses in present_by_session:
                    present_by_session[ses] += 1

        for session in sorted(all_sessions):
            # Only those who are expected in this session count (dropouts are not).
            expected = [
                sid
                for sid, data in subjects_with_sessions.items()
                if session in data["sessions"]
                or not (dropouts and dropouts.session_covered(sid, session))
            ]
            total_subjects = len(expected)
            # Heuristic: if a session exists in very few subjects, it's more likely a mislabeled session
            # than "missing" for everyone else.
            rare_threshold = max(
                1, int(round(total_subjects * 0.05))
            )  # 5% of subjects (min 1)
            # Special case: if we have many subjects, and only 1 or 2 have a specific session,
            # it's almost certainly a typo (e.g., 'boseline' vs 'baseline').
            very_rare_threshold = 2 if total_subjects >= 10 else 1

            present = present_by_session.get(session, 0)
            missing = total_subjects - present
            if present == 0:
                continue

            if present <= very_rare_threshold and total_subjects >= 5:
                # Find which subjects have this rare session
                rare_subjects = [
                    sid
                    for sid, data in subjects_with_sessions.items()
                    if session in data["sessions"]
                ]
                warnings.append(
                    (
                        "WARNING",
                        f"Potential typo/mislabeled session: '{session}'",
                        f"Appears only in {present} subject(s): {', '.join(rare_subjects)}",
                    )
                )
                continue

            if present <= rare_threshold and missing >= (
                total_subjects - rare_threshold
            ):
                warnings.append(
                    (
                        "WARNING",
                        f"Session {session} appears only in {present}/{total_subjects} subjects",
                        "This is often caused by a mislabeled session column/value (e.g., one accidental '2' among '1's).",
                    )
                )
                continue

            # Otherwise, list missing subjects, but keep it bounded.
            missing_subjects = [
                sid
                for sid in expected
                if session not in subjects_with_sessions[sid]["sessions"]
            ]
            missing_subjects = sorted(missing_subjects)
            if not missing_subjects:
                continue

            max_list = 50
            if len(missing_subjects) > max_list:
                shown = ", ".join(missing_subjects[:max_list])
                warnings.append(
                    (
                        "WARNING",
                        f"Session {session} missing for {len(missing_subjects)}/{total_subjects} subjects",
                        f"Subjects (showing first {max_list}): {shown}",
                    )
                )
            else:
                warnings.append(
                    (
                        "WARNING",
                        f"Session {session} missing for subjects",
                        ", ".join(missing_subjects),
                    )
                )

        return warnings

    def _check_non_session_consistency(self, subjects_without_sessions, dropouts=None):
        """Check consistency among subjects without sessions"""
        warnings = []

        # Find all modalities and tasks across subjects
        all_modalities = set()
        all_tasks = set()
        for data in subjects_without_sessions.values():
            all_modalities.update(data["modalities"])
            all_tasks.update(data["tasks"])

        # Check each subject has all modalities and tasks
        for subject_id, data in subjects_without_sessions.items():
            missing_modalities = all_modalities - data["modalities"]
            missing_tasks = all_tasks - data["tasks"]
            if dropouts:
                gone = {m for m in missing_modalities if dropouts.modality_missing(subject_id, m)}
                missing_modalities -= gone
                # a task is expected in the modalities the others have it in
                missing_tasks = {
                    task
                    for task in missing_tasks
                    if not {
                        m
                        for other in subjects_without_sessions.values()
                        if task in other["tasks"]
                        for m in other["task_modalities"][task]
                    }
                    <= gone
                }

            for modality in missing_modalities:
                warnings.append(("WARNING", f"Missing {modality} data", subject_id))

            for task in missing_tasks:
                warnings.append(("WARNING", f"Missing task {task}", subject_id))

        return warnings


def bids_validator_info(stats) -> dict:
    """{"engine", "version", "spec"} of the BIDS engine that ran, or {} when BIDS did not run."""
    info = (getattr(stats, "validator_info", None) or {}).get("bids_validator")
    return dict(info) if info else {}
