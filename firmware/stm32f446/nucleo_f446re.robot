*** Settings ***
Documentation     The unit tests and the two-hour replay on an emulated STM32F446RE, as the ELF files that a real
...               board would run. Times are in emulated seconds.
Library           OperatingSystem
Test Setup        Reset Emulation
Test Timeout      5 minutes

*** Variables ***
${BUILD}          ${CURDIR}/../../build

*** Keywords ***
Start
    [Arguments]    ${elf}
    Execute Command    mach create "nucleo_f446re"
    Execute Command    machine LoadPlatformDescription @${CURDIR}/stm32f446re.repl
    Execute Command    sysbus LoadELF @${elf}
    Create Log Tester    0
    Create Terminal Tester    sysbus.usart2    timeout=120
    Start Emulation

It Should End Well
    Wait For Line On Uart    exit status 00
    Should Not Be In Log    non existing peripheral
    Should Not Be In Log    unimplemented register

*** Test Cases ***
Unit Tests Pass On The Chip
    Start    ${BUILD}/test_f446.elf
    Wait For Line On Uart    , 0 failures
    It Should End Well

Replay Gives The Same Digits As On The Host
    ${expected}=    Get File    ${BUILD}/replay_host.txt
    @{lines}=    Evaluate    $expected.splitlines()
    Length Should Be    ${lines}    6
    Start    ${BUILD}/replay_f446.elf
    FOR    ${line}    IN    @{lines}
        ${sent}=    Wait For Next Line On Uart
        Should Be Equal    ${sent.Line}    ${line}
    END
    It Should End Well
