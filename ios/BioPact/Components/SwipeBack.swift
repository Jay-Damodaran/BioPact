#if canImport(UIKit)
import UIKit

// Screens that hide the navigation bar (goal detail, with its own round back button)
// would otherwise lose the iPhone's swipe-from-the-edge-to-go-back gesture.
extension UINavigationController: @retroactive UIGestureRecognizerDelegate {
    override open func viewDidLoad() {
        super.viewDidLoad()
        interactivePopGestureRecognizer?.delegate = self
    }

    public func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        viewControllers.count > 1
    }
}
#endif
