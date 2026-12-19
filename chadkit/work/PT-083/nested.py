import sys
sys.path[:0] = ["tests/roundtrip", "tests", "."]  # run from the repository root
import replay as R
def doc(items): return "# T\n\nIntro text.\n\n" + "\n".join(items) + "\n\nAfter text.\n"
for mark in ("-", "*", "1."):
    sub = "-" if mark != "*" else "*"
    ind = "   " if mark == "1." else "  "
    B = [f"{mark} one", f"{ind}{sub} one a", f"{ind}{sub} one b", f"{mark} two", f"{ind}{sub} two a", f"{mark} three"]
    def ins(i, s): x = B[:]; x.insert(i, s); return x
    def dele(i): x = B[:]; del x[i]; return x
    def sw(i, j): x = B[:]; x[i], x[j] = x[j], x[i]; return x
    def ch(i, s): x = B[:]; x[i] = s; return x
    cases = {
     "top bullet reworded": ch(3, f"{mark} two changed"),
     "sub-bullet reworded": ch(1, f"{ind}{sub} one a changed"),
     "bold added in a sub-bullet": ch(1, f"{ind}{sub} one **a**"),
     "sub-bullet added after another sub-bullet": ins(3, f"{ind}{sub} one c"),
     "sub-bullet added between two": ins(2, f"{ind}{sub} one ab"),
     "first sub-bullet added under a bullet that had none": B + [f"{ind}{sub} three a"],
     "top bullet added at the end": B + [f"{mark} four"],
     "top bullet added in the middle (after a sub-bullet)": ins(3, f"{mark} one-half"),
     "top bullet added at the start": ins(0, f"{mark} zero"),
     "sub-bullet deleted (one of two)": dele(2),
     "only sub-bullet deleted": dele(4),
     "last top bullet deleted": dele(5),
     "top bullet with its sub-bullets deleted": B[3:],
     "two sub-bullets swapped": sw(1, 2),
     "sub-bullet made a top bullet": ch(2, f"{mark} one b"),
     "top bullet made a sub-bullet": ch(5, f"{ind}{sub} three"),
     "third level added": ins(2, f"{ind}{ind}{sub} deep"),
     "paragraph after the list reworded": None,
    }
    print("==", mark)
    for name, after in cases.items():
        a = doc(after) if after else doc(B).replace("After text.", "After text changed.")
        o = R.outcome(R.body(doc(B), True), R.body(a, True))
        print(f"{o[0]:14} {name} | {o[1][:90]}")
