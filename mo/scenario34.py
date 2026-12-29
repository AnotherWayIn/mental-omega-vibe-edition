# SPDX-License-Identifier: GPL-3.0-or-later
"""Initialize the map header for a fresh scenario and bound both readers."""
def integrate(change):
    name='src/scenario.cpp'
    anchor='ScenarioClass::ScenarioClass(void)\n{\n\tReset();'
    change(name,anchor,'''ScenarioClass::ScenarioClass(void)
{
    StartX = StartY = Width = Height = -1;
    NumberStartingPoints = 0;
    for (int n = 0; n < int(ARRAY_SIZE(StartingPoints)); ++n)
        StartingPoints[n] = Point2D(0, 0);
    Reset();''','initialize the optional map header before a mission reads its starting positions.')
    for section in ('HEADER','SECTION'):
        anchor=f'NumberStartingPoints = ini.Get_Int({section}, "NumberStartingPoints", NumberStartingPoints);'
        change(name,anchor,anchor+'''
    if (NumberStartingPoints > int(ARRAY_SIZE(StartingPoints)))
        NumberStartingPoints = int(ARRAY_SIZE(StartingPoints));
    if (NumberStartingPoints < -1) NumberStartingPoints = -1;''',
               'bound the number of waypoints before reading the fixed starting position array.')
