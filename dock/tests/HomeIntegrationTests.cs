using Launcher.Core;

namespace Launcher.Tests
{
    internal static class HomeIntegrationTests
    {
        public static void Run()
        {
            T.Run("integrated Home: double press consumes its echoes and third tap", () => {
                var keys = new HomeKeyHandler(); var gesture = new HomeGesture();
                T.Eq(gesture.Feed(1, 1, 10), HomeGestureAction.Press, "first tap immediate");
                T.Eq(keys.FromEvdev(10, false), HomeKeyAction.Show, "opens immediately");
                gesture.Feed(1, 0, 10.05);
                T.Eq(gesture.Feed(1, 1, 10.2), HomeGestureAction.Double, "second tap selects destination");
                keys.ConsumeEvdev(10.2);
                T.Eq(keys.FromEvdev(10.21, false), HomeKeyAction.None, "duplicate raw copy cannot reopen");
                T.Eq(keys.FromWindow(10.8, false, true), HomeKeyAction.None, "claimed hidden window echo ignored");
                gesture.Feed(1, 0, 10.25);
                T.Eq(gesture.Feed(1, 1, 10.3), HomeGestureAction.None, "third tap does not launch twice");
                gesture.Feed(1, 0, 10.35);
                T.Eq(gesture.Feed(1, 1, 11), HomeGestureAction.Press, "later physical Home survives");
                T.Eq(keys.FromEvdev(11, false), HomeKeyAction.Show, "later raw Home is not a window echo");
            });
            T.Run("integrated Home: a double destination waits for an in-flight close", () => {
                var guard = new HomeCloseGuard(3); var gesture = new HomeGesture();
                gesture.Feed(1, 1, 10); guard.Arm(10);
                T.True(guard.TryBeginClose(10.15), "first close starts before second tap");
                gesture.Feed(1, 0, 10.16);
                T.Eq(gesture.Feed(1, 1, 10.2), HomeGestureAction.Double, "second tap selects Home");
                guard.Release(null); int launches = 0;
                guard.Release(() => launches++);
                T.Eq(launches, 0, "opening waits for the actual close completion");
                guard.CloseFinished();
                T.Eq(launches, 1, "one destination launch");
                T.True(!guard.TryBeginClose(20), "remaining closes cannot terminate reopened Home");
            });
        }
    }
}
