import sys
from pipeline.cut_desk import main

if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        from check_portable import check_ui
        check_ui()
    elif getattr(sys,'frozen',False) or sys.argv[1:]==['--advanced']:
        main()
    else:
        from pipeline.dialogue_app import main as dialogue
        dialogue()
