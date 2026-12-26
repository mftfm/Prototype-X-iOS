import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class VulkanLifecycleGateTests(unittest.TestCase):
    def test_gate_wraps_submit_present_acquire_and_idle(self):
        source = (ROOT / 'ios/source-port/PrototypeVulkanLifecycle.cpp').read_text(encoding='utf8')
        for name in ('vkQueueSubmit', 'vkQueuePresentKHR', 'vkAcquireNextImageKHR',
                     'vkQueueWaitIdle', 'vkDeviceWaitIdle'):
            self.assertIn(name, source)
        self.assertIn('g_changed.wait(lock, [] { return !g_suspended; });', source)
        self.assertIn('g_changed.wait(lock, [] { return g_active_calls == 0; });', source)

    def test_sdk_installs_gate_after_loading_device_functions(self):
        source = (ROOT / 'tools/prepare_source_port.py').read_text(encoding='utf8')
        self.assertIn('src/ui/vulkan/vulkan_device.cpp', source)
        self.assertIn('prototype_vulkan_install_lifecycle_gate(&dfn, device->device_,', source)

    def test_retry_releases_device_before_destruction(self):
        import sys
        sys.path.insert(0, str(ROOT / 'tools'))
        from prepare_source_port import vulkan_device_lifecycle
        source = vulkan_device_lifecycle("""namespace rex {
namespace ui {
namespace vulkan {
  device_create_info.pEnabledFeatures = &enabled_features;
  // Get the queues.
    vulkan_instance_->functions().vkDestroyDevice(device_, nullptr);
""")
        self.assertLess(source.index('remove_lifecycle_gate(device_)'), source.index('vkDestroyDevice'))
        self.assertIn('enabled_features.textureCompressionBC = supported_features.textureCompressionBC', source)
        gate = (ROOT / 'ios/source-port/PrototypeVulkanLifecycle.cpp').read_text(encoding='utf8')
        teardown = gate.split('void prototype_vulkan_remove_lifecycle_gate(')[1].split('void prototype_vulkan_install')[0]
        self.assertIn('g_device = VK_NULL_HANDLE', teardown)
        self.assertIn('g_installed = false', teardown)

    def test_uikit_observers_suspend_before_background_and_resume_active(self):
        source = (ROOT / 'ios/source-port/PrototypeSDLMain.mm').read_text(encoding='utf8')
        self.assertIn('UIApplicationWillResignActiveNotification', source)
        self.assertIn('UIApplicationDidBecomeActiveNotification', source)
        self.assertIn('prototype_vulkan_suspend(1)', source)
        self.assertIn('prototype_vulkan_suspend(0)', source)


if __name__ == '__main__':
    unittest.main()
