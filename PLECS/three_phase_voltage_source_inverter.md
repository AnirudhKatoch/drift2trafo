PLECS
dx
DEMO MODEL
| Three-Phase | Voltage | Source | Inverter |
| ----------- | ------- | ------ | -------- |
ImpactofBasicVSIModulationSchemesonHarmonics
| Last updated | in PLECS | 4.7.1 |     |
| ------------ | -------- | ----- | --- |
www.plexim.com
RequestaPLECSandPLECSCodertriallicense
GetthelatestRTBoxTargetSupportPackage
CheckthePLECSandRTBoxdocumentation

Three-PhaseVoltageSourceInverter
1 Overview
Thismodelshowsathree-phasevoltagesourceinverter(VSI).TheVSIisaninvertercircuitwhichcre-
atesACcurrentandvoltagefromaDCvoltagesource. ThreedifferentPulse-WidthModulation(PWM)
schemesarepresentedforcontrollingtheVSIoutput. Thesystemisdesignedtoachieveapowerrating
of10kW.
sw'
is_abc
V: Vdc Vdc V
V_3ph
Fig. 1: Three-phase voltage source inverter (VSI)
% Note
Thismodelcontainsmodelinitializationcommandsthatareaccessiblefrom:
PLECSStandalone: themenuSimulation>SimulationParameters... >Initializations
PLECSBlockset: rightclickintheSimulinkmodelwindow>ModelProperties>Callbacks>
InitFcn*
2 Model
2.1 Plant
A700VDCvoltagesourcesuppliespowertotheinverter. ThisDCsourcecouldrepresentanynumberof
systems,suchasabatterysystem,solararray,orrectifiercircuit. Theinverterconnectstoalow-voltage
(230V )50Hzgridsystem. Thelow-voltagegridisrepresentedasastiffACvoltagesource.
rms
Forgrid-tiedinvertersitiscommonpracticetochoosethegrid-connectinginductivereactancetobe5
to10%ofthebaseimpedancerating. Forthissystem,thegrid-connectingreactanceis10%ofthebase
impedance. Asmallparasiticresistanceisalsoincludedtomodellossesintheinductor.
Theinductorcurrentsareinitializedbasedonthedesiredpowerratingof10kWatunitypowerfactor.
Iftheinductorcurrentswerenotinitializedtherewouldbeatransientduringstart-upuntilthesteady-
stateoperatingconditionsarereached.
2.2 Controller
AConfigurableSubsystemnamed“Controller”containsthreecommonPWMmethodsforaVSI:Sine
PWM,SpaceVector(SV)PWM,andHysteresisPWM.TheConfigurableSubsystemincludesadynamic
maskwheredifferentcontrolparametersmaybeenteredaccordingtotheselectedmodulatortype.
Choosingdifferentmodulatortypespresentsdifferentcontrolparameters.
Typically,theVSIoutputterminalvoltageorreferencecurrentwouldbedynamicallycalculatedusing
closed-loopcontrolmethodsbutinthismodelfixedvaluesareused. Ineachmodulatorimplementation,
referencesignalsareprovidedthatdeterminetheVSIoutput.
www.plexim.com 2

Three-PhaseVoltageSourceInverter
SineandSVPWMconfigurations
FortheSinePWMandSVPWMimplementationsthereferencesignalisthedesiredaveragevoltageat
theVSIoutputterminals. ThephaseshiftbetweentheVSIoutputterminalvoltageandthegridvolt-
agedeterminestheVSIoutputcurrent. ThevoltagemagnitudeandangleoftheVSI(𝑉 )requiredto
inv
achieveratedcurrentoutput(𝐼 )isappliedasafixedmodulationindexandphaseshift.
rated
TheVSIterminaloutputvoltageisdeterminedbyrepresentingthebalancedthree-phasesystemas
single-phaseRMSequivalentmodel. Inthiscase,thegridvoltageisconsideredtobe𝑉 = 230𝑉 ∠0∘
grid rms
andtheimpedanceoftheseries-connectedinductorandresistoris𝑍 = 𝑅+2𝜋𝑓𝐿,where𝑓 corresponds
tothenominalgridfrequencyof50Hz. TheaveragevoltageoutputrequiredattheVSIterminalstopro-
ducesuchacurrentis𝑉 =𝑉 +𝑍·𝐼 ,where𝑉 isacomplexRMSvalue.
inv grid rated inv
NotethattheSpaceVectorPWMswitchingsequenceiscalculatedonlyonceperswitchingperiod(𝑇 ).
sw
Thisintroducesafixeddelayequalto𝑇 /2. Thephaseshiftofthereferencesignalisadjustedtocom-
sw
pensatefortheknowndelay.
TheSinePWMimplementationusestheSymmetricalPWMcomponent. Thecomponent’sSampling
parameterconfiguresdifferentmeansofsamplingthemodulationindexinput. WithNaturalsampling
techniques,asisthedefaultconfigurationinthiscontroller,nodelayisintroduced. However,ifRegular
(single update at min.)orRegular (single update at max.)samplingischosen,thenafixedde-
layof𝑇 sw /2wouldbeintroduced,similartoSVPWM.IfRegular (double update)samplingischosen,
thenthedelayis𝑇 /4.
sw
HysteresisPWMconfiguration
TheHysteresisPWMimplementationisacurrent-controlledPWMscheme,whichregulatestheoutput
currentoftheinvertertoareferencecurrentwithinaconstanthysteresisband. Thereferenceiscom-
paredwiththemeasuredoutputcurrentoftheinverter,“is_abc”.
3 Simulation
Thismodelisconfiguredtorunseveraldifferentexperimentsinordertocomparetheperformanceof
eachmodulator.
3.1 WaveformInspection
Eachmodulationschemewillimpacttheoutputwaveforms. YoucanexamineeffectthatdifferentPWM
methodshaveontheoutputvoltageandcurrentintheScopelabeled“VSIWaveforms”.
• RunthedefaultsimulationwithSine PWMconfiguredandsavetheScopetracewithanappropriate
label.
• Doubleclickthe“Controller”subsystemandchangethemodulationschemetoSV PWM.Anewcombo
boxfieldwiththeprompt“SVPWMmodulationstrategy”appears. Userscanchoosefromthefollow-
ingSVPWMstrategies.
• Symmetrical
• DPWM0
• DPWM1
• DPWM2
• DPWM3
• DPWMMIN
• DPWMMAX
RunandsavethetracestocomparethecurrentrippleondifferentregionsoftheACwaveform.
• ChangethemodulationschemetoHysteresis PWM.Duetothenon-periodicswitchingfrequencyin-
herenttohysteresiscurrentcontrol,theaveragedwaveformsoftheVSIoutputterminalvoltageswill
appearirregular.
www.plexim.com 3

Three-PhaseVoltageSourceInverter
3.2 TotalHarmonicDistortion(THD)
Re-runeacheachmodulatorandobservethephaseATHDintheDisplayblock. Youwillnoticethatthe
SymmetricalSVPWMgeneratesthelowestharmonicdistortionattheoutputwhencomparedtotheoth-
ersforthesameswitchingfrequency. Tab.1belowhighlightstheTHDresultsforeachmodulationstrat-
egy.
|            | Table 1: Total | Harmonic Distortion | results     |       |
| ---------- | -------------- | ------------------- | ----------- | ----- |
| PWM        |                |                     |             | THD   |
| Sine       |                |                     |             | 7.24% |
| SVPWM      |                |                     | Symmetrical | 6.15% |
|            |                |                     | DPWM0       | 8.22% |
|            |                |                     | DPWM1       | 8.7%  |
|            |                |                     | DPWM2       | 8.22% |
|            |                |                     | DPWM3       | 7.72% |
|            |                |                     | DPWMMIN     | 8.22% |
|            |                |                     | DPWMMAX     | 8.22% |
| Hysteresis |                |                     |             | 8.41% |
3.3 HarmonicSpectrumAnalysis
ThePLECSScopecanbeusedtovisualizethethree-phasecurrentsharmonicspectrumassociatedwith
eachmodulationscheme.
• CleartheprevioussimulationresultsandrunthesimulationwiththeSine PWMconfiguration. Ifone
wantsalsotoseetheharmoniccomponentspresentinthevoltagewaveforms,thePeriodicAverage
blockmustbecommentedthrough.
• Theharmonicspresentineachwaveformmaybeviewedbyclickingthe buttonatthetopofthe
ScopetoviewtheFourierspectrumofthesignals.
• TomatchFig.2,settheSetbasefrequency: tothefundamentalfrequency(50Hz),andspecify500
fortheNumberofFourierCoefficients,N.ThesesettingsareconfiguredsotheFourierspectrumre-
sultsshowtheharmonicsupto25kHz,or2.5timestheswitchingfrequencyof10kHzforSinePWM
andSVPWM.
• IntheScopeParameters,settheScalingtoAbsolute, linear,andzoominonthey-axis.
• Re-runtheaboveforeachmodulationscheme.
FortheSinePWMandSVPWMschemes,thedominantharmonicsarecenteredaroundintegermul-
tiplesoftheswitchingfrequency. NoticethatwithHysteresisPWMtheharmonicsgeneratedarenon-
periodicandhavefrequencycontentacrosstheharmonicspectrum,asseeninFig.3.
3.4 Hysterersisband
Oneadditionalstudytoconsideristheeffectthatthehysteresisbandhasonthesimulationspeedand
waveforms.
• Doubleclickthe“Controller”subsystemandselecttheHysteresis PWMconfiguration.
• ReducetheHysteresis Bandsettingbyanorderofmagnitude.
• Observehowthecurrentwaveformbetterresemblesthereferencecurrent. Notethatthesimulation
speedisimpactedduetorequiringofsmallertimesteps.
www.plexim.com 4

Three-PhaseVoltageSourceInverter
Fourier: Phase Currents
0.0 0.5 1.0 1.5 2.0 × 1e4
Frequency / Hz
A
/
tnerruC
2
1
0
Fig. 2: Zoomed in Fourier spectrum using Sinusoidal PWM controller
Fourier: Phase Currents
0.0 0.5 1.0 1.5 2.0 × 1e4
Frequency / Hz
A
/
tnerruC
2
1
0
Fig. 3: Zoomed in Fourier spectrum using Hysteresis PWM controller
4 Conclusion
Thismodeldiscussestheoperationofanunregulatedthree-phaseVSIandimplementsthreemajor
modulationtechniquesforitsoperation. Theharmonicsgeneratedbyeachmodulationstrategyarecom-
pared.
www.plexim.com 5

RevisionHistory:
PLECS4.4.1 Firstrelease
PLECS4.7.1 Usetheupdated
librarySpace
VectorPWM
modulatorblock
HowtoContactPlexim:
☎
+41445335100 Phone
+41445335101 Fax
✉
PleximGmbH Mail
Technoparkstrasse1
8005Zurich
Switzerland
info@plexim.com Email @
https://www.plexim.com Web
PLECSDemoModel
©2002–2026byPleximGmbH
ThesoftwarePLECSdescribedinthisdocumentisfurnishedunderalicenseagreement. Thesoftware
maybeusedorcopiedonlyunderthetermsofthelicenseagreement. Nopartofthismanualmaybe
photocopiedorreproducedinanyformwithoutpriorwrittenconsentfromPleximGmbH.
PLECSisaregisteredtrademarkofPleximGmbH.MATLAB,SimulinkandSimulinkCoderareregis-
teredtrademarksofTheMathWorks,Inc. Otherproductorbrandnamesaretrademarksorregistered
trademarksoftheirrespectiveholders.