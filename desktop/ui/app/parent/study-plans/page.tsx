import { ComingSoon } from "@/components/soon";

export default function StudyPlansPage() {
  return (
    <ComingSoon
      title="Study plans"
      summary="A day-by-day plan to the next exam for each child, built from what they already know."
      phase="Phase 3 · AI layer"
      audience="parents"
      bullets={[
        "Set an exam date and how long your child can study each day.",
        "See which topic to read, how many questions to do, and when to take a mock test.",
        "Each weak topic comes with the textbook paragraph to read first.",
        "You see the plan, and so does your child.",
      ]}
    />
  );
}
