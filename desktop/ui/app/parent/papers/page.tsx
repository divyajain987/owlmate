import { ComingSoon } from "@/components/soon";

export default function PapersPage() {
  return (
    <ComingSoon
      title="Papers"
      summary="Make a practice paper for any set of chapters, in your school's format, as a Word or PDF file."
      phase="Phase 2 · Paper generator"
      audience="parents"
      bullets={[
        "Choose the chapters and how the marks are split between question types.",
        "Questions are picked to balance easy, medium and hard, without repeats.",
        "Download it as Word or PDF, to print or edit.",
        "Matches your school's paper pattern, not a generic one.",
      ]}
    />
  );
}
