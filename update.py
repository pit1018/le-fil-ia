"""Met le site à jour : collecte des flux, résumés en français, génération de la page."""
import build
import collect
import summarize

if __name__ == "__main__":
    collect.main()
    summarize.main()
    build.build()
