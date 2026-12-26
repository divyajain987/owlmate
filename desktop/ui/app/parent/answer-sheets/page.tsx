import { ComingSoon } from "@/components/soon";

export default function AnswerSheetsPage() {
  return (
    <ComingSoon
      title="Answer sheets"
      summary="Photograph a handwritten answer sheet and get it marked, with feedback on every answer."
      phase="Extras · Answer-sheet marking"
      audience="parents"
      bullets={[
        "Photograph each page with your phone or webcam.",
        "Handwriting is read and matched to the questions; you fix anything it isn't sure about.",
        "Multiple-choice answers are marked instantly; written answers are marked against the marking scheme.",
        "Get a marked report you can download.",
      ]}
    />
  );
}
