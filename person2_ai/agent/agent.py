
from uuid import uuid4
from pathlib import Path

from person2_ai.voice.stt import transcribe_audio
from person2_ai.voice.tts import speak_text
from person2_ai.llm.extraction import extract_recipe

from person2_ai.agent.state_machine import (
    AgentSession,
    AgentState,
    AgentStateMachine,
)
from person2_ai.agent.memory import AgentMemory
from person2_ai.agent.tools import AgentTools
from person2_ai.agent.demo_cache import get_demo_result, save_demo_result


class AaharSetuAgent:
    """Main controller for the AaharSetu recipe workflow."""

    def __init__(self):
        self.session = AgentSession(
            session_id=str(uuid4())
        )

        self.machine = AgentStateMachine(self.session)
        self.memory = AgentMemory()
        self.tools = AgentTools()

        self.spoken_response = ""
        self.audio_path = None
        self.tts_error = None

        self.memory.remember(
            "session_id",
            self.session.session_id,
        )
        self.memory.add_event("session_started")

    def _get_clarification_questions(
        self,
        recipe: dict,
    ) -> list[str]:

        questions = []
        ingredients = recipe.get("ingredients", [])

        if not ingredients:
            questions.append(
                "No ingredients were identified. "
                "Please provide the recipe ingredients."
            )

        for ingredient in ingredients:
            name = ingredient.get("name", "Unknown ingredient")

            if not ingredient.get("name"):
                questions.append(
                    "Please confirm the ingredient name."
                )

            if ingredient.get("requires_confirmation"):
                questions.append(
                    f"Please confirm the quantity and unit for {name}."
                )

        if recipe.get("yield_requires_confirmation"):
            questions.append(
                "Please confirm the total production quantity and unit."
            )

        return list(dict.fromkeys(questions))

    def _build_kannada_readback(self, status: dict) -> str:
        """Construct a Kannada recipe read-back using extracted data."""

        recipe = status.get("recipe", {})
        ingredients = recipe.get("ingredients", [])
        warnings = status.get("allergen_warnings", {})

        parts = ["à²¨à²®à²¸à³à²•à²¾à²°. à²¨à²¿à²®à³à²® à²°à³†à²¸à²¿à²ªà²¿à²¯ à²µà²¿à²µà²°à²—à²³à³ à²‡à²²à³à²²à²¿à²µà³†."]

        product_name = recipe.get("product_name")

        if product_name:
            parts.append(
                f"à²¨à³€à²µà³ {product_name} à²¤à²¯à²¾à²°à²¿à²¸à³à²¤à³à²¤à²¿à²¦à³à²¦à³€à²°à²¿."
            )

        if ingredients:
            parts.append("à²¬à²³à²¸à²¿à²¦ à²ªà²¦à²¾à²°à³à²¥à²—à²³à³:")

            for ingredient in ingredients:
                name = (
                    ingredient.get("name_kn")
                    or ingredient.get("name")
                    or "à²¤à²¿à²³à²¿à²¯à²¦ à²ªà²¦à²¾à²°à³à²¥"
                )

                quantity = ingredient.get("qty_g")

                if quantity is None:
                    quantity = ingredient.get("quantity")

                unit = ingredient.get("unit") or ""

                if quantity is not None:
                    parts.append(
                        f"{name}, {quantity:g} {unit}."
                    )
                else:
                    parts.append(
                        f"{name}, à²ªà³à²°à²®à²¾à²£à²µà²¨à³à²¨à³ à²¦à³ƒà²¢à³€à²•à²°à²¿à²¸à²¬à³‡à²•à³."
                    )

        yield_g = recipe.get("yield_g")

        if yield_g is not None:
            parts.append(
                f"à²’à²Ÿà³à²Ÿà³ à²‰à²¤à³à²ªà²¾à²¦à²¨à³†à²¯ à²ªà³à²°à²®à²¾à²£ {yield_g:g} à²—à³à²°à²¾à²‚."
            )

        detected = warnings.get("detected_allergens", [])

        allergen_labels_kn = {
            "gluten_cereals": "à²—à³à²²à³‚à²Ÿà²¨à³ à²¹à³Šà²‚à²¦à²¿à²°à³à²µ à²§à²¾à²¨à³à²¯à²—à²³à³",
            "peanuts_tree_nuts": "à²•à²¡à²²à³†à²•à²¾à²¯à²¿ à²®à²¤à³à²¤à³ à²®à²°à²¦ à²¬à³€à²œà²—à²³à³",
            "milk": "à²¹à²¾à²²à³",
            "eggs": "à²®à³Šà²Ÿà³à²Ÿà³†",
            "soy": "à²¸à³‹à²¯à²¾",
            "fish": "à²®à³€à²¨à³",
            "crustaceans": "à²šà²¿à²ªà³à²ªà³à²®à³€à²¨à³",
            "sulphites": "à²¸à²²à³à²«à³ˆà²Ÿà³â€Œà²—à²³à³",
        }

        if detected:
            parts.append("à²—à²®à²¨à²¿à²¸à²¿. à²…à²²à²°à³à²œà²¨à³ à²Žà²šà³à²šà²°à²¿à²•à³† à²‡à²¦à³†.")

            for allergen in detected:
                allergen_id = allergen.get("allergen_id", "")

                label = allergen_labels_kn.get(
                    allergen_id,
                    "à²…à²²à²°à³à²œà²¨à³",
                )

                source = allergen.get("source_ingredient", "")

                source_kn = source

                for ingredient in ingredients:
                    if ingredient.get("name") == source:
                        source_kn = (
                            ingredient.get("name_kn")
                            or source
                        )
                        break

                parts.append(
                    f"{source_kn} à²ªà²¦à²¾à²°à³à²¥à²¦à²²à³à²²à²¿ "
                    f"{label} à²ªà²¤à³à²¤à³†à²¯à²¾à²—à²¿à²¦à³†."
                )

        cross_contact = warnings.get("cross_contact", {})

        if cross_contact.get("status") == "unknown":
            parts.append(
                "à²ªà²¦à²¾à²°à³à²¥à²—à²³ à²¨à²¡à³à²µà²¿à²¨ à²…à²¡à³à²¡ à²¸à²‚à²ªà²°à³à²•à²¦ à²®à²¾à²¹à²¿à²¤à²¿ "
                "à²¤à²¿à²³à²¿à²¦à²¿à²²à³à²². à²¦à²¯à²µà²¿à²Ÿà³à²Ÿà³ à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿."
            )

        if status.get("state") == AgentState.NEEDS_CLARIFICATION.value:
            parts.append(
                "à²•à³†à²²à²µà³ à²µà²¿à²µà²°à²—à²³à³ à²¸à³à²ªà²·à³à²Ÿà²µà²¾à²—à²¿à²²à³à²². "
                "à²¦à²¯à²µà²¿à²Ÿà³à²Ÿà³ à²…à²µà³à²—à²³à²¨à³à²¨à³ à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿ à²®à²¤à³à²¤à³ à²¸à²°à²¿à²ªà²¡à²¿à²¸à²¿."
            )
        else:
            parts.append(
                "à²¦à²¯à²µà²¿à²Ÿà³à²Ÿà³ à²ˆ à²µà²¿à²µà²°à²—à²³à²¨à³à²¨à³ à²ªà²°à²¿à²¶à³€à²²à²¿à²¸à²¿. "
                "à²Žà²²à³à²²à²µà³‚ à²¸à²°à²¿à²¯à²¾à²—à²¿à²¦à³†à²¯à³‡?"
            )

        return " ".join(parts)

    def _generate_readback(self, status: dict) -> dict:
        """Generate spoken Kannada response without breaking recipe processing."""

        self.spoken_response = self._build_kannada_readback(status)

        self.memory.remember(
            "spoken_response",
            self.spoken_response,
        )

        try:
            output_path = (
                Path("outputs")
                / "tts"
                / f"{self.session.session_id}_readback.wav"
            )

            result = speak_text(
                text=self.spoken_response,
                output_path=str(output_path),
                language_code="kn-IN",
            )

            self.audio_path = result["output_path"]
            self.tts_error = None

            self.memory.add_event(
                "kannada_readback_generated",
                {
                    "audio_path": self.audio_path,
                },
            )

        except Exception as exc:
            self.audio_path = None
            self.tts_error = str(exc)

            self.memory.add_event(
                "tts_error",
                {"error": str(exc)},
            )

        return self.get_status()

    def _validate_recipe(self, recipe: dict) -> dict:
        """Process recipe and decide the next agent state."""

        processed = self.tools.process_recipe(recipe)

        self.machine.set_recipe(processed)

        self.memory.remember("recipe", processed)

        warnings = self.tools.get_allergen_warnings(processed)

        self.memory.remember("allergen_warnings", warnings)

        self.memory.add_event(
            "recipe_processed",
            {
                "ingredient_count": len(
                    processed.get("ingredients", [])
                ),
                "allergen_status": warnings.get(
                    "overall_status"
                ),
            },
        )

        questions = self._get_clarification_questions(
            processed
        )

        if questions:
            self.machine.request_clarification(questions)

            self.memory.add_event(
                "clarification_requested",
                {"questions": questions},
            )
        else:
            self.machine.transition(
                AgentState.AWAITING_CONFIRMATION
            )

            self.memory.add_event(
                "recipe_awaiting_confirmation"
            )

        status = self.get_status()

        return self._generate_readback(status)

    def process_audio(self, audio_path: str) -> dict:
        """Run the audio-to-recipe workflow with demo cache fallback."""

        try:
            self.machine.transition(AgentState.LISTENING)
            self.machine.transition(AgentState.TRANSCRIBING)

            cached_result = None

            try:
                cached_result = get_demo_result(audio_path)
            except Exception as cache_error:
                self.memory.add_event(
                    "demo_cache_lookup_failed",
                    {"error": str(cache_error)},
                )

            transcription = None
            transcript = ""
            recipe = None

            if cached_result:
                transcript = cached_result.get("transcript", "")
                recipe = cached_result.get("extraction_result")

                self.memory.add_event(
                    "demo_cache_hit",
                    {"audio": Path(audio_path).name},
                )

            else:
                try:
                    transcription = transcribe_audio(
                        audio_path,
                        language_code="kn-IN",
                    )

                    transcript = transcription.get("transcript", "")

                    if not transcript.strip():
                        raise ValueError(
                            "No speech was detected in the audio."
                        )

                    self.memory.add_event("live_audio_transcribed")

                except Exception as stt_error:
                    if not cached_result:
                        self.memory.add_event(
                            "live_stt_failed",
                            {"error": str(stt_error)},
                        )
                        raise

            if not transcript or not transcript.strip():
                raise ValueError(
                    "Cached or live transcript is empty."
                )

            self.machine.set_transcript(transcript)
            self.memory.remember("transcript", transcript)

            self.memory.add_event(
                "audio_transcribed",
                {
                    "language": (
                        transcription.get("language_code", "kn-IN")
                        if transcription else "kn-IN"
                    ),
                    "duration_seconds": (
                        transcription.get("duration_seconds")
                        if transcription else None
                    ),
                    "source": "cache" if cached_result else "live",
                },
            )

            self.machine.transition(AgentState.EXTRACTING)

            if recipe is None:
                recipe = extract_recipe(transcript)

                if not cached_result:
                    try:
                        save_demo_result(
                            audio_path=audio_path,
                            transcript=transcript,
                            extraction_result=recipe,
                        )
                        self.memory.add_event("demo_cache_saved")
                    except Exception as cache_error:
                        self.memory.add_event(
                            "demo_cache_save_failed",
                            {"error": str(cache_error)},
                        )

            self.memory.add_event("recipe_extracted")
            self.machine.transition(AgentState.VALIDATING)

            return self._validate_recipe(recipe)

        except Exception as exc:
            if self.session.state != AgentState.ERROR:
                self.machine.fail(str(exc))

                self.memory.add_event(
                    "agent_error",
                    {"error": str(exc)},
                )

            raise

    def process_transcript(self, transcript: str) -> dict:
        """Run extraction and validation using supplied text."""

        try:
            if not transcript or not transcript.strip():
                raise ValueError("Transcript cannot be empty.")

            self.machine.transition(AgentState.LISTENING)

            self.machine.transition(AgentState.TRANSCRIBING)

            self.machine.set_transcript(transcript)

            self.memory.remember("transcript", transcript)

            self.memory.add_event("transcript_received")

            self.machine.transition(AgentState.EXTRACTING)

            recipe = extract_recipe(transcript)

            self.memory.add_event("recipe_extracted")

            self.machine.transition(AgentState.VALIDATING)

            return self._validate_recipe(recipe)

        except Exception as exc:
            if self.session.state != AgentState.ERROR:
                self.machine.fail(str(exc))

                self.memory.add_event(
                    "agent_error",
                    {"error": str(exc)},
                )

            raise

    def submit_clarifications(
        self,
        updated_recipe: dict,
    ) -> dict:
        """Revalidate recipe after maker corrections."""

        if self.session.state != AgentState.NEEDS_CLARIFICATION:
            raise ValueError(
                "Agent is not waiting for clarification."
            )

        try:
            self.machine.resolve_clarification()

            self.memory.add_event(
                "maker_provided_clarification"
            )

            return self._validate_recipe(updated_recipe)

        except Exception as exc:
            if self.session.state != AgentState.ERROR:
                self.machine.fail(str(exc))

                self.memory.add_event(
                    "agent_error",
                    {"error": str(exc)},
                )

            raise

    def confirm_recipe(self) -> dict:
        """Accept the recipe after maker approval."""

        self.machine.confirm_recipe()

        self.memory.remember(
            "maker_confirmed",
            True,
        )

        self.memory.add_event("maker_confirmed_recipe")

        return self.get_status()

    def reject_recipe(self) -> dict:
        """Return a rejected recipe for correction."""

        self.machine.reject_recipe()

        self.memory.remember(
            "maker_confirmed",
            False,
        )

        self.memory.add_event("maker_rejected_recipe")

        return self.get_status()

    def get_status(self) -> dict:
        """Return current session, recipe and speech information."""

        recipe = self.session.recipe

        if recipe:
            summary = self.tools.get_recipe_summary(recipe)

            warnings = self.tools.get_allergen_warnings(
                recipe
            )
        else:
            summary = {}
            warnings = {}

        return {
            "session_id": self.session.session_id,
            "state": self.session.state.value,
            "transcript": self.session.transcript,
            "recipe": recipe,
            "recipe_summary": summary,
            "allergen_warnings": warnings,
            "clarification_questions": (
                self.session.clarification_questions
            ),
            "maker_confirmed": self.session.maker_confirmed,
            "spoken_response": self.spoken_response,
            "audio_path": self.audio_path,
            "tts_error": self.tts_error,
            "error": self.session.error_message,
            "memory": self.memory.get_context(),
            "event_history": self.memory.get_events(),
        }

    def correct_recipe(self, updated_recipe: dict) -> dict:
        """Apply maker corrections and revalidate the recipe."""

        if self.session.state != AgentState.AWAITING_CONFIRMATION:
            raise ValueError(
                "Recipe is not awaiting maker confirmation."
            )

        if not updated_recipe:
            raise ValueError("Corrected recipe cannot be empty.")

        try:
            self.machine.reject_recipe()

            self.memory.add_event(
                "maker_submitted_recipe_correction"
            )

            self.memory.remember(
                "maker_confirmed",
                False
            )

            return self._validate_recipe(updated_recipe)

        except Exception as exc:
            if self.session.state != AgentState.ERROR:
                self.machine.fail(str(exc))

            self.memory.add_event(
                "correction_error",
                {"error": str(exc)}
            )

            raise

    def process_correction_transcript(self, transcript: str) -> dict:
        """Understand and apply a maker's spoken recipe correction."""

        from person2_ai.llm.correction import interpret_correction

        if self.session.state != AgentState.AWAITING_CONFIRMATION:
            raise ValueError(
                "Recipe must be awaiting confirmation before correction."
            )

        if not transcript or not transcript.strip():
            raise ValueError("Correction transcript cannot be empty.")

        self.memory.remember("correction_transcript", transcript)
        self.memory.add_event("maker_correction_received")

        result = interpret_correction(
            transcript=transcript,
            recipe=self.session.recipe
        )

        if not result.get("success"):
            question = result.get(
                "question",
                "Please repeat the correction clearly."
            )

            self.memory.add_event(
                "correction_needs_clarification",
                {"question": question}
            )

            status = self.get_status()
            status["correction_needs_clarification"] = True
            status["correction_question"] = question

            return status

        updated_status = self.correct_recipe(result["recipe"])

        updated_status["correction_needs_clarification"] = False
        updated_status["corrected_ingredient"] = result.get(
            "corrected_ingredient"
        )
        updated_status["corrected_quantity"] = result.get(
            "new_quantity"
        )
        updated_status["corrected_unit"] = result.get(
            "new_unit"
        )

        return updated_status

    def process_correction_audio(self, audio_path: str) -> dict:
        """Transcribe and apply a maker's spoken recipe correction."""

        if self.session.state != AgentState.AWAITING_CONFIRMATION:
            raise ValueError(
                "Recipe must be awaiting confirmation before correction."
            )

        try:
            transcription = transcribe_audio(
                audio_path,
                language_code="kn-IN"
            )

            transcript = transcription.get("transcript", "").strip()

            if not transcript:
                raise ValueError(
                    "No speech detected. Please record the correction again."
                )

            self.memory.add_event(
                "correction_audio_transcribed",
                {
                    "transcript": transcript,
                    "language": transcription.get("language_code", "kn-IN"),
                    "duration_seconds": transcription.get("duration_seconds")
                }
            )

            self.machine.set_transcript(transcript)

            result = self.process_correction_transcript(transcript)

            result["correction_transcript"] = transcript

            return result

        except Exception as exc:
            self.memory.add_event(
                "correction_audio_error",
                {"error": str(exc)}
            )
            raise

    def process_clarification_transcript(self, transcript: str) -> dict:
        """Process a maker's spoken or typed clarification."""

        from person2_ai.llm.clarification import interpret_clarification

        if self.session.state != AgentState.NEEDS_CLARIFICATION:
            raise ValueError("Agent is not waiting for clarification.")

        if not transcript or not transcript.strip():
            raise ValueError("Clarification answer cannot be empty.")

        if not self.session.clarification_questions:
            raise ValueError("No pending clarification question found.")

        question = self.session.clarification_questions[0]

        self.memory.remember("clarification_transcript", transcript)
        self.memory.add_event("maker_clarification_received", {
            "transcript": transcript,
            "question": question
        })

        result = interpret_clarification(
            transcript=transcript,
            recipe=self.session.recipe,
            question=question
        )

        if not result.get("success"):
            follow_up = result.get(
                "question",
                "Please repeat your answer clearly."
            )

            self.memory.add_event(
                "clarification_needs_follow_up",
                {"question": follow_up}
            )

            status = self.get_status()
            status["clarification_needs_follow_up"] = True
            status["clarification_question"] = follow_up

            return status

        updated_status = self.submit_clarifications(
            result["recipe"]
        )

        updated_status["clarification_needs_follow_up"] = False
        updated_status["clarified_field"] = result.get("updated_field")
        updated_status["clarified_quantity"] = result.get("new_quantity")
        updated_status["clarified_unit"] = result.get("new_unit")

        return updated_status

    def process_clarification_audio(self, audio_path: str) -> dict:
        """Transcribe and process a maker's clarification audio."""

        if self.session.state != AgentState.NEEDS_CLARIFICATION:
            raise ValueError("Agent is not waiting for clarification.")

        try:
            transcription = transcribe_audio(
                audio_path,
                language_code="kn-IN"
            )

            transcript = transcription.get("transcript", "").strip()

            if not transcript:
                raise ValueError(
                    "No speech detected. Please record your answer again."
                )

            self.memory.add_event(
                "clarification_audio_transcribed",
                {
                    "transcript": transcript,
                    "language": transcription.get("language_code", "kn-IN"),
                    "duration_seconds": transcription.get("duration_seconds")
                }
            )

            self.machine.set_transcript(transcript)

            result = self.process_clarification_transcript(transcript)

            result["clarification_transcript"] = transcript

            return result

        except Exception as exc:
            self.memory.add_event(
                "clarification_audio_error",
                {"error": str(exc)}
            )
            raise
