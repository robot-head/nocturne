"""Local unsigned verification conditions. A verdict applies to its displayed goal only."""
from dataclasses import dataclass

from atelier_front import Span
from atelier_scope import pairs, signature
from atelier_sundance import Circuit, Unsupported, Verdict, require

WORDS = {"u8": 8, "u16": 16, "u32": 32, "u64": 64}
CONTRACT = {"requires", "ensures", "try_ensures", "decreases"}


@dataclass(frozen=True, slots=True)
class Goal:
    label: str
    span: Span
    verdict: Verdict


def text(tokens):
    return tuple(t.text for t in tokens)


def span(tokens):
    require(tokens)
    return Span(tokens[0].span.start, tokens[-1].span.end)


def body(item, fn):
    tokens = item.tokens
    matched, missing = pairs(text(tokens))
    require(not missing and matched.get(fn.body) == len(tokens)-1)
    return tokens[fn.body+1:-1]


def conditions(item, fn, module):
    """Match inline clauses and the repository's typed companion predicates."""
    head = item.tokens[:fn.body]
    first = text(head).index("fn")
    names = text(head)[first+2:]
    require(names and names[0] == "(")
    end = pairs(names)[0][0]+1
    require(names[end:end+2] == ("->", fn.result))
    end += 2
    if names[end:end+2] == ("eff", "["):
        end = pairs(names)[0][end+1]+1
    require(not fn.effects)
    fields = {"requires": [], "ensures": []}
    while end < len(names):
        tag = names[end]
        require(tag in fields)
        start = end+1
        end = next((i for i in range(start, len(names)) if names[i] in CONTRACT), len(names))
        part = head[first+2+start:first+2+end]
        fields[tag].append((text(part), span(part), tag))
    for tag in fields:
        companion = tag+"_"+fn.name
        items = [row.item for row in module.intervals if row.item.name == companion]
        if not items:
            continue
        require(len(items) == 1)
        other = signature(items[0])
        require(other and other.simple and other.result == "bool" and not other.effects)
        expected = [(p.name, p.type) for p in fn.args]
        if tag == "ensures":
            expected.append(("result", fn.result))
        require([(p.name, p.type) for p in other.args] == expected)
        # This span is on the target's name. It stays valid if a private
        # companion moves to another source offset without changing meaning.
        fields[tag].append((text(body(items[0], other)), head[first+1].span, companion))
    require(sum(map(len, fields.values())) <= 8)
    return fields


class Conditions:
    def __init__(self, fn, clauses):
        self.fn, self.post = fn, clauses["ensures"]
        types = {p.type for p in fn.args}
        if fn.result != "bool":
            types.add(fn.result)
        require(len(types) == 1 and types <= WORDS.keys() and all(not p.passing for p in fn.args))
        self.word = next(iter(types))
        self.query = Circuit(WORDS[self.word], [p.name for p in fn.args])
        require("result" not in self.query.locals)
        self.goals = []
        for words, where, label in clauses["requires"]:
            predicate = self.query.expression(words)
            require(self.query.sorts[predicate])
            self.check(label+" defined", where, self.query.defined(predicate))
            self.query.assume(predicate)
        if clauses["requires"]:
            self.check("preconditions reachable", clauses["requires"][-1][1], self.query.add(23, 1))

    def check(self, label, where, goal):
        require(len(self.goals) < 24)
        self.goals.append(Goal(label, where, self.query.check(goal)))

    def evaluate(self, tokens, label, boolean=False):
        q = self.query
        term = q.expression(text(tokens))
        require(q.sorts[term] == boolean)
        defined = q.defined(term)
        self.check(label, span(tokens), defined)
        q.assume(defined)
        return term

    def finish(self, tokens):
        if text(tokens[:1]) == ("return",) and text(tokens[-1:]) == (";",):
            tokens = tokens[1:-1]
        q = self.query
        boolean = self.fn.result == "bool"
        q.locals["result"] = self.evaluate(tokens, "result defined", boolean)
        for words, where, label in self.post:
            self.check(label, where, q.expression(words))

    def straight(self, tokens):
        # Bind immutable straight-line values in execution order. A later
        # check can assume earlier expressions returned normally.
        while text(tokens[:1]) == ("let",):
            names = text(tokens)
            require(";" in names and "=" in names)
            stop, equal = names.index(";"), names.index("=")
            require(equal < stop and names[1].isidentifier() and names[1] != "result")
            require(names[1] not in self.query.locals)
            require(names[2:equal] in ((), (":", self.word)))
            value = self.evaluate(tokens[equal+1:stop], names[1]+" defined")
            self.query.locals[names[1]] = value
            tokens = tokens[stop+1:]
        self.finish(tokens)

    def loop(self, tokens):
        """Initiation, one arbitrary inductive step, and the exit path."""
        from copy import deepcopy

        names = text(tokens)
        require(";" in names and "=" in names and "invariant" in names and "{" in names)
        start, equal = names.index(";"), names.index("=")
        require(names[:2] == ("let", "mut") and equal < start)
        variable = names[2]
        require(variable.isidentifier() and variable not in self.query.locals and variable != "result")
        require(names[3:equal] in ((), (":", self.word)))
        require(names[start+1:start+2] == ("while",))
        inv, block = names.index("invariant"), names.index("{")
        require(start+2 < inv < block and names[block+1:block+3] == (variable, "="))
        end = pairs(names)[0].get(block)
        require(end and names[end-1] == ";")
        predicate, guard = tokens[inv+1:block], tokens[start+2:inv]
        q = self.query
        q.locals[variable] = self.evaluate(tokens[equal+1:start], "initializer defined")
        self.check("invariant entry", span(predicate), q.expression(text(predicate)))
        # Fresh state instead of the initial value. The step must work for
        # every state satisfying the invariant, including interior values.
        q.locals[variable] = q.add(0, name=variable)
        q.assume(q.expression(text(predicate)))
        test = self.evaluate(guard, "loop guard defined", True)
        exit_query = deepcopy(q)
        q.assume(test)
        q.locals[variable] = self.evaluate(tokens[block+3:end-1], "loop step defined")
        self.check("invariant preserved", span(predicate), q.expression(text(predicate)))
        self.query = exit_query
        exit_query.assume(exit_query.add(24, test))
        self.finish(tokens[end+1:])


def obligations(item, module, imports=()):
    """Demand query for a declaration. Decline a partial or unsupported translation in full."""
    fn = signature(item)
    if fn is None or fn.name.startswith(("requires_", "ensures_", "invariant_")):
        return ()
    try:
        require(len(item.tokens) <= 512 and sum(row.item.name == fn.name
                                               for row in module.intervals) == 1)
        statements = body(item, fn)
        proof = Conditions(fn, conditions(item, fn, module))
        if text(statements[:2]) == ("let", "mut"):
            proof.loop(statements)
        else:
            proof.straight(statements)
        return tuple(proof.goals)
    except Unsupported:
        return (Goal("outside unsigned profile", item.body, Verdict("unsupported", 0)),)
