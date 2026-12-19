const localBuild = process.env.SYNTHPULSE_ADHOC === '1'

module.exports = {
  ...require('../builder.cjs'),
  mac: {
    target: ['dmg', 'zip'],
    category: 'public.app-category.productivity',
    icon: 'app/icon.png',
    darkModeSupport: true,
    ...(localBuild ? { identity: '-', hardenedRuntime: false } : {}),
    extendInfo: {
      NSMicrophoneUsageDescription: 'Gebruik je microfoon voor spraakgesprekken in SynthPulse.',
      NSCameraUsageDescription: 'Deel je camerabeeld tijdens een gesprek in SynthPulse.'
    }
  }
}
