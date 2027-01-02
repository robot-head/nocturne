"""Exercise the Vesper parser through its checked shared-library boundary."""
import unittest

from vesh_syntax import Kind, SyntaxFault, parse


class ScriptTests(unittest.TestCase):
    def test_devbox_separator(self):
        pipe, = parse('vscan "WARN" |~> crucible exec -- jq --raw-output .msg |>> vrel --count').children
        stage = pipe.children[2]
        self.assertEqual([p.kind for p in stage.children],
                         [Kind.ARGUMENT, Kind.OPTION, Kind.ARGUMENT, Kind.ARGUMENT, Kind.ARGUMENT])
        self.assertEqual([p.tokens[0].raw for p in stage.children], ["exec", "--", "jq", "--raw-output", ".msg"])
        for invalid in ("vscan x -- foo", "crucible -- hi"):
            with self.assertRaises(SyntaxFault):
                parse(invalid)

    def test_bind_and_transaction(self):
        script = ('let cap logs = path"./données";\n'
                  'try --preview draft { walk [@cwd=logs] |> vrel --sum=size }\n'
                  'on_fail { prism sysinfo }')
        root = parse(script)
        binding, attempt = root.children
        self.assertEqual((binding.kind, attempt.kind), (Kind.LET, Kind.TRY))
        self.assertEqual(attempt.offset, script.encode().index(b"try"))
        main, fallback = attempt.children
        self.assertEqual([x.kind for x in (main, fallback)], [Kind.SCRIPT]*2)
        walk, edge, vrel = main.children[0].children
        grant, = walk.children
        self.assertEqual([t.raw for t in grant.tokens], ["@cwd", "=", "logs"])
        self.assertEqual(edge.tokens[0].kind, Kind.ROW)
        self.assertEqual(vrel.children[0].kind, Kind.OPTION)
        self.assertEqual(fallback.children[0].children[0].tokens[1].raw, "sysinfo")

    def test_parallel_and_deadline(self):
        root = parse('spawn j = fork { a => vscan "x", b => vscan "y" } join concat '
                     '|>> vrel --project=offset !> vwire within 500.ms()')
        job, = root.children
        pipe, duration = job.children
        self.assertEqual((job.kind, duration.kind), (Kind.SPAWN, Kind.TIME))
        self.assertEqual([t.raw for t in duration.tokens], ["500.ms", "(", ")"])
        fork, edge, _, diag, _ = pipe.children
        self.assertEqual((edge.tokens[0].kind, diag.tokens[0].kind), (Kind.TILE, Kind.DIAG))
        self.assertEqual([n.tokens[0].raw for n in fork.children], ["a", "b"])

    def test_no_expansion(self):
        root = parse('let x = "--remove";\nfetch [@net=grant] --token=secret"do not echo" $x')
        option, arg = root.children[1].children[0].children[-2:]
        self.assertEqual(option.tokens[-1].kind, Kind.SECRET)
        self.assertEqual(arg.tokens[0].kind, Kind.VAR)
        self.assertNotIn("do not echo", repr(option))
        flow = parse('unlink [@dir(+lookup,+unlink)=cwd] glob(in cwd, "-*")')
        glob = flow.children[0].children[0].children[1]
        self.assertEqual(glob.kind, Kind.ARGUMENT)
        self.assertEqual(glob.tokens[-2].raw, '"-*"')

    def test_errors_precede_execution(self):
        scripts = ('prism sysinfo; $(name)', 'x || y', 'open &', 'x; y |>', 'x --=foo',
                   'walk [@cwd=]', 'walk [@dir()=cwd]', 'walk > x >> y', 'walk < x < y',
                   'fork { walk } join concat', 'fork { a, b }', 'x --key=', 'prism',
                   'spawn j = walk within 0ms', 'spawn j = walk within 86401s',
                   'spawn j = walk within 10.ms', 'try --invalid {}', 'let x =',
                   'try {'*33+'walk'+'}'*33, 'try { x } on_fail { y', '$empty/somewhere',
                   'x |> }', 'x\x1b[2J', 'x\u202ey', 'x > "oops', 'x; '*2049, 'x'*65537)
        for text in scripts:
            with self.subTest(text=text[:45]), self.assertRaises(SyntaxFault):
                parse(text)
        with self.assertRaises(SyntaxFault) as err:
            parse('walk > x >> y')
        self.assertEqual(err.exception.offset, 9)

    def test_empty_and_max_depth(self):
        self.assertEqual(parse("# empty\n").children, ())
        script = "try {"*32+"prism sysinfo"+"}"*32
        self.assertEqual(parse(script).children[0].kind, Kind.TRY)
        self.assertEqual(len(parse("x;"*2048).source), 4096)


if __name__ == "__main__":
    unittest.main(verbosity=2)
