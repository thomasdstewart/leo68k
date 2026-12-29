"""Generate D review plots from the working project, without changing C."""

from subprocess import run

from scripts.integrated import OUT
from scripts.pcb_pdf import without_file_id
from scripts.schematic_pdf import without_timestamp


def export(name, layers, *options):
    run(["kicad-cli", "pcb", "export", "pdf", "--black-and-white", "--layers", layers,
         *options, "-o", name, "leo68k.kicad_pcb"], cwd=OUT, check=True)


def merge(name, pages):
    for page in pages:
        path = OUT/page
        path.write_bytes(without_timestamp(path.read_bytes()))
    run(["pdfunite", *pages, name], cwd=OUT, check=True)
    path = OUT/name
    path.write_bytes(without_file_id(path.read_bytes()))


def stack(folder, layers, name):
    export(folder, ",".join(layers), "--mode-separate", "--common-layers", "Edge.Cuts")
    merge(name, [f"{folder}/leo68k-{layer.replace('.', '_')}.pdf" for layer in layers])


def main():
    export("front.pdf", "F.Fab,F.Silkscreen,Edge.Cuts")
    export("back.pdf", "B.Fab,B.Silkscreen,Edge.Cuts", "--mirror")
    merge("placement.pdf", ["front.pdf", "back.pdf"])
    stack("copper", ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], "board.pdf")
    stack("process", ["F.Paste", "B.Paste", "F.Mask", "B.Mask", "F.Silkscreen", "B.Silkscreen"],
          "process.pdf")
    path = OUT/"schematic.pdf"
    path.write_bytes(without_timestamp(path.read_bytes()))


if __name__ == "__main__":
    main()
