import assert from "node:assert/strict";
import test from "node:test";
import {
  activeNameTaken,
  choosePayer,
  findParticipantByName,
  normaliseParticipantName,
  participantNameKey,
} from "./names.ts";

const people = [
  { id: "1", display_name: "Hania" },
  { id: "2", display_name: "Hania Maria" },
  { id: "3", display_name: "Łukasz" },
];

test("normalises ends and internal whitespace without changing case", () => {
  assert.equal(normaliseParticipantName("  Hania   Maria \n"), "Hania Maria");
  assert.equal(normaliseParticipantName("\tŁukasz\t"), "Łukasz");
  assert.equal(participantNameKey(" Hania "), participantNameKey("hania"));
  assert.equal(participantNameKey("ŁUKASZ"), participantNameKey("łukasz"));
  assert.equal(participantNameKey("   "), "");
});

test("finds an existing person instead of treating the name as new", () => {
  assert.equal(findParticipantByName(people, " hania ")?.id, "1");
  assert.equal(findParticipantByName(people, "HANIA MARIA")?.id, "2");
  assert.equal(findParticipantByName(people, "Ola"), undefined);
  assert.equal(findParticipantByName(people, "  "), undefined);
  assert.equal(activeNameTaken(people, "Łukasz"), true);
  assert.equal(activeNameTaken(people, "Łukasz", "3"), false);
});

test("choosePayer reuses a typed name and keeps an explicit pick", () => {
  assert.deepEqual(choosePayer(people, "  hania ", null), {
    payer_participant_id: "1",
  });
  const twins = [
    { id: "a", display_name: "Ala" },
    { id: "b", display_name: "Ala" },
  ];
  assert.deepEqual(choosePayer(twins, "Ala", "b"), {
    payer_participant_id: "b",
  });
  assert.deepEqual(choosePayer(people, "  Beata   Maria ", null), {
    payer_name: "Beata Maria",
  });
  assert.throws(() => choosePayer(people, "   ", null), /Wskaż, kto zapłacił/);
});
