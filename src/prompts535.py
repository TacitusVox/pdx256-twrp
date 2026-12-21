# SPDX-License-Identifier: GPL-2.0-only
"""Read a single answer, without repeating the surrounding operation."""
LIMIT=3
RETURN_CHOICES=('HOME','MANUAL','STUCK')
SCREEN_CHOICES=('MENU','PAGE','LOGO','SONY','BLACK','ERROR','OTHER','?')


class TooManyResponses(Exception):
    pass

def ask(title, choices, *, exact=False, before=None):
    """A new question gets its own budget. Never infer consent or choose a default."""
    choices=tuple(choices)
    if not choices or (exact and len(choices)!=1):
        raise ValueError('invalid_prompt')
    menu=' / '.join(choices)
    prompt=title+'  ['+menu+' / STOP] > '
    for count in range(1,LIMIT+1):
        if before is not None:
            before()
        raw=input(prompt)
        word=raw.strip().upper()
        if word=='STOP' or (word in ('CANCEL','NO') and choices in
                (('SONY',),('WRITE TWRP A',),('RESTORE SONY A',))):
            return None
        answer=raw if exact else word
        if answer in choices:
            return answer
        suffix='No write sent.' if exact else 'No command sent.'
        if count==LIMIT:
            print(f'Unexpected response ({count}/{LIMIT}). {suffix} Stopping here.',flush=True)
            raise TooManyResponses()
        print(f'Unexpected response ({count}/{LIMIT}). {suffix} Please try again.',flush=True)

def practice():
    print('Practice only. No phone or project files are used. STOP cancels.',flush=True)
    try:
        for message,words,exact in (
            ('Type ready in any letter case.',('READY',),False),
            ('Type PRACTICE ONLY exactly as shown.',('PRACTICE ONLY',),True),
            ('For the main TeamWin menu, type MENU.',SCREEN_CHOICES,False)):
            if ask(message,words,exact=exact) is None:
                print('Practice cancelled.')
                return 0
    except TooManyResponses:
        return 2
    except (KeyboardInterrupt,EOFError):
        print('\nPractice stopped.')
        return 2
    print('Practice complete. No phone commands were sent.')
    return 0
