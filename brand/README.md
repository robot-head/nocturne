# Nocturne identification

The outer capability ring encodes linearity, pinning, contention and LIFO
ordering. The eclipse represents the nucleus and its memory envelope, the
evening star represents Vesper, and the three bars represent Strata.

The title page defines the vector mark with native Typst primitives.
`python3 scripts/manuscript.py --write` exports the matching SVG for the
site. The PDF remains self-contained.

* [boot.txt](boot.txt) is the 7-bit serial and Conduit splash. Use LF line
  endings, retain leading spaces, and keep control sequences out of this file.
* [sysinfo.txt](sysinfo.txt) and [login.txt](login.txt) are the supplied
  examples. Account names, grants, package counts and verification results
  in the examples are illustrative. A live terminal must obtain those values
  from the current system. The login design has five content lines with a
  one-line margin above and below in a seven-row presentation.

Run the live cards on a Linux development host with Vesper and the
pinned Chorus sources available. See the [build guide](../README.md).

```sh
bin/conduit --boot
bin/vesh --login </dev/null
bin/prism sysinfo
bin/prism sysinfo --json
bin/vesh -c 'prism sysinfo'
```

The live cards draw only the left columns from the text examples.
They identify the host account, version in the Nucleus manifest,
current host architecture, actual Vesper source line count and session
grants. A checker installed on disk does not establish a verified system.
By default the session has no directory or network grant. Give it a
directory from an existing [Oxbow image](../services/oxbow/) explicitly.

```sh
bin/vesh --image sample.oxbow --cwd notes --write --login </dev/null
```

The badge distinguishes read (`r`), create (`c`), truncate (`t`),
create plus truncate (`w`) and unlink (`u`). Unlink requires the
additional `--unlink` grant.
