#!/bin/bash
# Comprehensive accuracy test across all modalities
DIR="test_real_data"
PASS=0
FAIL=0

test_query() {
    local query="$1"
    local expected="$2"
    local desc="$3"

    result=$(semfind "$query" "$DIR" -n 1 2>/dev/null | head -3)
    first_file=$(echo "$result" | grep -oE '[^ ]+$' | head -1)

    if echo "$first_file" | grep -q "$expected"; then
        echo "  ✅ $desc"
        echo "     → $first_file"
        PASS=$((PASS + 1))
    else
        echo "  ❌ $desc"
        echo "     Expected: *$expected*"
        echo "     Got: $first_file"
        FAIL=$((FAIL + 1))
    fi
}

echo ""
echo "═══════════════════════════════════════════"
echo "  semfind accuracy test — real-world data"
echo "═══════════════════════════════════════════"
echo ""

echo "── Text → Text ────────────────────────────"
test_query "transformer self-attention mechanism" "notes_ml_research" "ML notes match transformer query"
test_query "how to cook carbonara pasta recipe" "recipe_pasta_carbonara" "Recipe matches cooking query"
test_query "jazz chord progression improvisation" "music_theory_notes" "Music theory matches jazz query"
test_query "GPT-4 multimodal benchmark performance" "notes_ml_research" "ML notes match GPT-4 query"
test_query "guitar fingerpicking blues technique" "music_theory_notes" "Music theory matches guitar query"

echo ""
echo "── Text → PDF (cross-modal) ──────────────"
test_query "attention mechanism neural network paper" "attention_is_all_you_need" "Finds the actual transformer paper"
test_query "large language model scaling few-shot" "gpt3_language_models" "Finds GPT-3 paper"
test_query "GPT-4 technical report capabilities" "gpt4_technical_report" "Finds GPT-4 paper"

echo ""
echo "── Text → Image (cross-modal) ────────────"
test_query "close-up photograph of an insect" "ant_macro" "Finds ant macro photo"
test_query "famous renaissance painting portrait" "mona_lisa" "Finds Mona Lisa"
test_query "rabbit animal in grass" "rabbit" "Finds rabbit photo"

echo ""
echo "── Text → Video (cross-modal) ────────────"
test_query "cooking food kitchen" "cooking_pasta" "Finds cooking video"
test_query "playing guitar music lesson strings" "guitar_lesson" "Finds guitar lesson video"

echo ""
echo "── Text → Audio (cross-modal) ────────────"
test_query "piano classical music instrument" "classical_piano" "Finds classical piano audio"
test_query "saxophone jazz improvisation" "jazz_saxophone" "Finds jazz saxophone audio"

echo ""
echo "═══════════════════════════════════════════"
echo "  Results: $PASS passed, $FAIL failed"
echo "═══════════════════════════════════════════"
echo ""

# Speed test
echo "── Speed benchmark ─────────────────────────"
for i in 1 2 3 4 5; do
    time semfind "transformer architecture" "$DIR" -n 3 > /dev/null 2>&1
done 2>&1 | grep real
echo ""
