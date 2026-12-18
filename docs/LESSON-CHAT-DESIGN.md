# Contextual lesson chat — implemented

The November17 proposal is implemented as the private contextual lesson tutor. See [LESSON-TUTOR.md](LESSON-TUTOR.md) for the live source/persistence/API/measurement/privacy and recovery contract. The original proposal remains in Git history at bb3fa10.

The implementation uses a credit-eligible Responses API connection rather than a hosted Codex CLI identity. Questions are saved before inference; validated answers appear after persistence through polling. It does not claim token-streaming, automatic mastery or public Q&A sharing.
