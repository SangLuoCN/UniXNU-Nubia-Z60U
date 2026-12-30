"""Hold the real issuer for the private copy, then allow rendering from scratch."""
from capture26 import swap

def display(text):
    # Keep the source race counter. Reduce repetitive color telemetry so
    # lifecycle and fault records retain space in the same fixed log window.
    text=swap(text,'static unsigned serial=0;','static unsigned serial=0,changes=0,failures=0;')
    text=swap(text,'            if(serial<=6 || !(serial&(serial-1)) || (noteworthy && serial<=256)) {', '''            if(noteworthy)++changes;
            if(p.mismatch || p.sourceMoved || p.aliasMismatch)++failures;
            if(serial<=6 || !(serial&(serial-1)) ||
               (noteworthy && changes && !(changes&(changes-1))) ||
               ((p.mismatch || p.sourceMoved || p.aliasMismatch) && failures<=6)) {''')
    return text
