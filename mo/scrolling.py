# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the current desktop pointer for camera controls and draw the result this tick."""
from pathlib import Path

def integrate(change):
    src='src/scroll.cpp'
    text=Path('vendor/ra2-decomp',src).read_text(encoding='latin1')
    a=text.index('void ScrollClass::Scroll_Edge(')
    b=text.index('\n}',a)+2
    edge=text[a:b]
    # Preserve the game's eight direction zones, cursor shapes, terrain bounds
    # and speed table. Only remove the slow acceleration and trailing motion.
    begin=edge.index('bool player_scrolled')
    end=edge.index('int width = VideoModeWidth;')
    edge=edge[:begin]+'''if (!at_screen_edge) return;
        DirType dir;
        Dir256 direction;
        '''+edge[end:]
    edge=edge.replace('direction = dir.As_Dir256();\n\t\t\t}', 'direction = dir.As_Dir256();')
    begin=edge.index('int rate = 8 - Inertia;')
    end=edge.index('if (Keyboard->Down(KN_RMOUSE))',begin)
    edge=edge[:begin]+'''int rate = Bound((int)Options.ScrollRate + 1, 1, 8);
            '''+edge[end:]
    edge=edge[:edge.index('Scroll_Map(facing, distance, true);')]+'''Scroll_Map(facing, distance, true);
            }
    }
}'''
    change(src,text[a:b],edge,'honour the selected speed from the first edge sample and stop on exit.')
    old='void ScrollClass::Scroll_AI(void)'
    change(src,old,'''// MouseCursor's saved point can still be from the previous update.
static Point2D MO_ScrollPoint()
{
    POINT p;
    Point2D mouse = MouseCursor->Get_Mouse_Point();
    if (GetCursorPos(&p)) {
        mouse.X = p.x;
        mouse.Y = p.y;
        MouseCursor->Convert_Coordinate(mouse.X, mouse.Y);
    }
    return mouse - TacticalRect.Top_Left();
}

'''+old,'read the latest bounded pointer without changing order or selection coordinates.')
    for call in ('Map.Scroll_Coast','Scroll_Edge'):
        change(src,call+'(point);','''if (TacticalMap) {
                    Point2D before = TacticalMap->DesiredTacticalCoord;
                    '''+call+'''(MO_ScrollPoint());
                    // Rendering precedes Tactical::AI. Commit only our own movement.
                    if (before != TacticalMap->DesiredTacticalCoord)
                        TacticalMap->Set_Tactical_Position(TacticalMap->DesiredTacticalCoord);
                }''','apply '+call+' before the current picture is drawn.')
