import { ComingSoon } from "@/components/soon";

export default function StudyPlanPage() {
  return (
    <ComingSoon
      title="Study plan"
      summary="A day-by-day plan to the exam, built from what you already know and what you don't."
      phase="Phase 3 · AI layer"
      audience="students"
      bullets={[
        "Set your exam date and how long you can study each day.",
        "See which topic to read, how many questions to do, and when to take a mock test.",
        "Each weak topic comes with the textbook paragraph to read first.",
        "The plan updates as your scores change.",
      ]}
    />
  );
}
