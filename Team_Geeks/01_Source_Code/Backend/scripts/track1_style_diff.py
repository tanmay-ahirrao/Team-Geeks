"""Compare two files written by track1_style_dump.mjs. Prints every element/state that differs; exit 1 if any."""
import json, sys
a, b = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:3])
props = "display position top right bottom left width height min-width min-height max-width max-height margin-top margin-right margin-bottom margin-left padding-top padding-right padding-bottom padding-left box-sizing overflow-x overflow-y z-index flex-grow flex-shrink flex-basis flex-direction flex-wrap align-items align-self justify-content grid-template-columns gap color background-color background-image opacity visibility border-top-width border-top-style border-top-color border-right-width border-bottom-width border-left-width border-top-left-radius border-top-right-radius border-bottom-left-radius border-bottom-right-radius box-shadow outline-width outline-style outline-color font-family font-size font-weight font-style line-height letter-spacing text-align text-decoration-line text-transform white-space overflow-wrap transform transform-origin transition-property animation-name animation-iteration-count cursor pointer-events zoom object-fit user-select clip clip-path".split()
bad = 0
for state in sorted(set(a) | set(b)):
    ea, eb = a.get(state), b.get(state)
    if ea is None or eb is None:
        print("MISSING STATE", state); bad += 1; continue
    if list(ea) != list(eb):
        print("DOM CHANGED in", state, len(ea), "vs", len(eb)); bad += 1; continue
    for k in ea:
        if ea[k] != eb[k]:
            bad += 1
            pa, pb = ea[k].split("|"), eb[k].split("|")
            print(state, k, {props[i]: (pa[i], pb[i]) for i in range(len(pa)) if pa[i] != pb[i]})
print("states compared:", len(a), "differences:", bad)
sys.exit(1 if bad else 0)
